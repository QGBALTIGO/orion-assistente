import UIKit
import WebKit
import CoreLocation

@main final class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    func application(_ application: UIApplication, didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let window=UIWindow(frame:UIScreen.main.bounds)
        window.rootViewController=PortalController()
        window.makeKeyAndVisible()
        self.window=window
        return true
    }
}

enum PortalPolicy {
    static let hosts:Set<String> = ["orionagenda.pro","orion-assistente-production.up.railway.app"]
    static func trusted(_ url:URL?) -> (origin:String,tenant:String)? {
        guard let url, let c=URLComponents(url:url,resolvingAgainstBaseURL:false),c.scheme=="https",let h=c.host,hosts.contains(h),c.user==nil,c.password==nil,c.port==nil,c.fragment==nil else{return nil}
        let parts=c.percentEncodedPath.split(separator:"/").map(String.init)
        guard parts.count==2,parts[0]=="entregador",let t=UUID(uuidString:parts[1]),c.percentEncodedQuery==nil || c.percentEncodedQuery=="primeiro-acesso=1" else{return nil}
        return ("https://"+h,t.uuidString.lowercased())
    }
    static func validKey(_ value:String)->Bool { UUID(uuidString:value)?.uuidString.lowercased()==value }
    static func validCSRF(_ value:String)->Bool { value.range(of:"^[A-Za-z0-9_-]{16,128}$",options:.regularExpression) != nil }
}

final class RedirectGuard: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session:URLSession,task:URLSessionTask,willPerformHTTPRedirection response:HTTPURLResponse,newRequest request:URLRequest,completionHandler:@escaping(URLRequest?)->Void){completionHandler(nil)}
}

final class PortalController:UIViewController,WKNavigationDelegate,WKScriptMessageHandler,CLLocationManagerDelegate {
    private var web:WKWebView?
    private var portal:URL?
    private var origin:String="", tenant:String=""
    private let manager=CLLocationManager()
    private var state="stopped", active:Session?, pending:Session?
    private var lastUpload:Date = .distantPast
    private var inFlight=false
    private let guardDelegate=RedirectGuard()
    private lazy var http:URLSession={
        let c=URLSessionConfiguration.ephemeral
        c.httpShouldSetCookies=false;c.httpCookieStorage=nil;c.timeoutIntervalForRequest=8;c.timeoutIntervalForResource=12
        return URLSession(configuration:c,delegate:guardDelegate,delegateQueue:nil)
    }()
    private struct Session:Equatable {let origin:String,tenant:String,key:String,csrf:String}
    override func viewDidLoad(){
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        manager.delegate=self
        manager.desiredAccuracy=kCLLocationAccuracyBest
        manager.distanceFilter=kCLDistanceFilterNone
        manager.activityType = .automotiveNavigation
        manager.pausesLocationUpdatesAutomatically=false
        manager.allowsBackgroundLocationUpdates=true
        manager.showsBackgroundLocationIndicator=true
        if let raw=UserDefaults.standard.string(forKey:"portal"),let url=URL(string:raw),PortalPolicy.trusted(url) != nil {open(url)}else{setup()}
    }
    private func setup(){
        let title=UILabel();title.text="Orion Entregas";title.font = .boldSystemFont(ofSize:26)
        let info=UILabel();info.text="Cole o link oficial da central do entregador. A localização é compartilhada somente enquanto você estiver disponível e autorizar.";info.numberOfLines=0
        let input=UITextField();input.placeholder="https://orionagenda.pro/entregador/…";input.borderStyle = .roundedRect;input.keyboardType = .URL;input.autocapitalizationType = .none;input.autocorrectionType = .no
        let button=UIButton(type:.system);button.setTitle("Abrir central",for:.normal)
        button.addAction(UIAction{[weak self,weak input] _ in
            guard let self,let raw=input?.text,let u=URL(string:raw.trimmingCharacters(in:.whitespacesAndNewlines)),PortalPolicy.trusted(u) != nil else{return}
            UserDefaults.standard.set(u.absoluteString,forKey:"portal");self.open(u)
        },for:.touchUpInside)
        let stack=UIStackView(arrangedSubviews:[title,info,input,button]);stack.axis = .vertical;stack.spacing=16;stack.translatesAutoresizingMaskIntoConstraints=false;view.addSubview(stack)
        NSLayoutConstraint.activate([stack.topAnchor.constraint(equalTo:view.safeAreaLayoutGuide.topAnchor,constant:28),stack.leadingAnchor.constraint(equalTo:view.leadingAnchor,constant:24),stack.trailingAnchor.constraint(equalTo:view.trailingAnchor,constant:-24)])
    }
    private func open(_ url:URL){
        guard let trusted=PortalPolicy.trusted(url) else{return}
        portal=url;origin=trusted.origin;tenant=trusted.tenant;view.subviews.forEach{$0.removeFromSuperview()}
        let config=WKWebViewConfiguration();config.websiteDataStore = .default();config.userContentController.add(self,name:"OrionNativeLocation")
        let web=WKWebView(frame:.zero,configuration:config);self.web=web;web.navigationDelegate=self;web.translatesAutoresizingMaskIntoConstraints=false;view.addSubview(web)
        NSLayoutConstraint.activate([web.leadingAnchor.constraint(equalTo:view.leadingAnchor),web.trailingAnchor.constraint(equalTo:view.trailingAnchor),web.topAnchor.constraint(equalTo:view.safeAreaLayoutGuide.topAnchor),web.bottomAnchor.constraint(equalTo:view.bottomAnchor)])
        web.load(URLRequest(url:url))
    }
    private func samePortal(_ url:URL?)->Bool{
        guard let t=PortalPolicy.trusted(url) else{return false}
        return t.origin==origin && t.tenant==tenant
    }
    func webView(_ webView:WKWebView,decidePolicyFor navigationAction:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void){
        if samePortal(navigationAction.request.url){decisionHandler(.allow);return}
        if navigationAction.navigationType == .linkActivated,let url=navigationAction.request.url,url.scheme=="https"{UIApplication.shared.open(url)}
        decisionHandler(.cancel)
    }
    func userContentController(_ controller:WKUserContentController,didReceive message:WKScriptMessage){
        guard message.name=="OrionNativeLocation",message.frameInfo.isMainFrame,samePortal(web?.url),
            message.frameInfo.securityOrigin.protocol=="https",
            "https://"+message.frameInfo.securityOrigin.host==origin,
            let raw=message.body as? String,let data=raw.data(using:.utf8),let m=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any],let type=m["type"] as? String else{return}
        switch type{
        case "status":reply()
        case "stop":stop(revoke:true);reply()
        case "start":
            guard UIApplication.shared.applicationState == .active,m["tenant"] as? String==tenant,
                  let key=m["sharing_key"] as? String,PortalPolicy.validKey(key),let csrf=m["csrf"] as? String,PortalPolicy.validCSRF(csrf) else{state="denied";reply();return}
            pending=Session(origin:origin,tenant:tenant,key:key,csrf:csrf)
            if manager.authorizationStatus == .notDetermined{state="permission";reply();manager.requestWhenInUseAuthorization()}
            else{launchPending()}
        default:break
        }
    }
    private func reply(){
        guard samePortal(web?.url),let data=try? JSONSerialization.data(withJSONObject:["state":state]),let json=String(data:data,encoding:.utf8) else{return}
        web?.evaluateJavaScript("window.OrionNativeLocationReceive?.("+json+")")
    }
    private func launchPending(){
        guard let s=pending else{return}
        guard UIApplication.shared.applicationState == .active else{state="permission";reply();return}
        guard [.authorizedWhenInUse,.authorizedAlways].contains(manager.authorizationStatus),manager.accuracyAuthorization == .fullAccuracy,CLLocationManager.locationServicesEnabled() else{pending=nil;state="denied";reply();return}
        stop(revoke:false);active=s;pending=nil;lastUpload = .distantPast;state="waiting";manager.startUpdatingLocation();reply()
    }
    func locationManagerDidChangeAuthorization(_ manager:CLLocationManager){
        if [.denied,.restricted].contains(manager.authorizationStatus){stop(revoke:true);state="denied";reply();return}
        if pending != nil{launchPending()}
    }
    func locationManager(_ manager:CLLocationManager,didUpdateLocations locations:[CLLocation]){
        guard let s=active,let fix=locations.last,fix.horizontalAccuracy>=0,fix.horizontalAccuracy<=150,abs(fix.timestamp.timeIntervalSinceNow)<=25,!inFlight,Date().timeIntervalSince(lastUpload)>=5 else{return}
        lastUpload=Date();inFlight=true
        let body:[String:Any]=["sharing_key":s.key,"latitude":fix.coordinate.latitude,"longitude":fix.coordinate.longitude,"observed_at":ISO8601DateFormatter().string(from:fix.timestamp)]
        send(s,method:"PUT",body:body){[weak self] code in
            guard let self else{return};self.inFlight=false;guard self.active==s else{return}
            if (200..<300).contains(code){self.state="active"}
            else if [401,403,409].contains(code){self.stop(revoke:false);self.state="session-ended"}
            else{self.state="network"}
            self.reply()
        }
    }
    func locationManager(_ manager:CLLocationManager,didFailWithError error:Error){
        if (error as? CLError)?.code == .denied{stop(revoke:true);state="denied"}else{state="waiting"}
        reply()
    }
    private func send(_ s:Session,method:String,body:[String:Any],completion:@escaping(Int)->Void){
        guard let url=URL(string:s.origin+"/api/v1/entregador/"+s.tenant+"/location"),let host=url.host,PortalPolicy.hosts.contains(host),let body=try? JSONSerialization.data(withJSONObject:body),let web else{completion(0);return}
        web.configuration.websiteDataStore.httpCookieStore.getAllCookies{[weak self] cookies in
            guard let self else{return}
            guard let cookie=cookies.first(where:{$0.name=="__Host-orion_session" && $0.domain==host && $0.isSecure && ($0.expiresDate ?? .distantFuture)>Date()}) else{completion(401);return}
            var req=URLRequest(url:url);req.httpMethod=method;req.httpBody=body
            req.setValue(cookie.name+"="+cookie.value,forHTTPHeaderField:"Cookie")
            req.setValue(s.csrf,forHTTPHeaderField:"X-Orion-CSRF");req.setValue(s.origin,forHTTPHeaderField:"Origin");req.setValue("application/json",forHTTPHeaderField:"Content-Type")
            self.http.dataTask(with:req){_,response,_ in DispatchQueue.main.async{completion((response as? HTTPURLResponse)?.statusCode ?? 0)}}.resume()
        }
    }
    private func stop(revoke:Bool){
        let old=active;active=nil;pending=nil;manager.stopUpdatingLocation();state="stopped"
        if revoke,let old{send(old,method:"DELETE",body:["sharing_key":old.key]){_ in}}
    }
}
