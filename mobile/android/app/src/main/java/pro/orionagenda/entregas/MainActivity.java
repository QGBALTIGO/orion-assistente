package pro.orionagenda.entregas;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebChromeClient;
import android.widget.*;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import androidx.webkit.JavaScriptReplyProxy;
import org.json.JSONObject;
import java.util.ArrayList;

public final class MainActivity extends Activity {
    private WebView web;
    private String portal,origin,tenant;
    private boolean visible;
    private Pending pending;
    private static final int GPS_REQUEST=100;
    private static final class Pending {
        final String key,csrf; final JavaScriptReplyProxy reply;
        Pending(String key,String csrf,JavaScriptReplyProxy reply){this.key=key;this.csrf=csrf;this.reply=reply;}
    }
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        if(Build.VERSION.SDK_INT>=35)getWindow().setDecorFitsSystemWindows(true);
        String saved=getPreferences(MODE_PRIVATE).getString("portal","");
        if(TrackingPolicy.portalTenant(saved)!=null)openPortal(saved);else showSetup();
    }
    private void showSetup(){
        LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(32,80,32,24);
        TextView title=new TextView(this);title.setText("Orion Entregas");title.setTextSize(26);title.setTextColor(Color.rgb(24,39,64));layout.addView(title);
        TextView info=new TextView(this);info.setText("Cole o link da Central do entregador enviado pela empresa. O GPS será ativado somente quando você autorizar e ficar disponível.");layout.addView(info);
        EditText input=new EditText(this);input.setHint("https://orionagenda.pro/entregador/…");input.setInputType(android.text.InputType.TYPE_TEXT_VARIATION_URI);input.setSingleLine(true);layout.addView(input);
        Button start=new Button(this);start.setText("Abrir central");layout.addView(start);
        start.setOnClickListener(v->{String value=input.getText().toString().trim();if(TrackingPolicy.portalTenant(value)==null){input.setError("Use o link oficial da Orion.");return;}getPreferences(MODE_PRIVATE).edit().putString("portal",value).apply();openPortal(value);});
        setContentView(layout);
    }
    private boolean trusted(String url){return origin!=null&&origin.equals(TrackingPolicy.origin(url))&&tenant!=null&&tenant.equals(TrackingPolicy.portalTenant(url));}
    private void openPortal(String url){
        portal=url;origin=TrackingPolicy.origin(url);tenant=TrackingPolicy.portalTenant(url);
        web=new WebView(this);web.getSettings().setJavaScriptEnabled(true);web.getSettings().setDomStorageEnabled(true);web.getSettings().setAllowFileAccess(false);web.getSettings().setAllowContentAccess(false);
        web.getSettings().setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);web.getSettings().setGeolocationEnabled(false);web.getSettings().setSupportMultipleWindows(false);
        CookieManager.getInstance().setAcceptCookie(true);CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        WebView.setWebContentsDebuggingEnabled(false);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest req){
                String target=req.getUrl().toString();
                if(!req.isForMainFrame())return !trusted(target);
                if(trusted(target))return false;
                if(req.hasGesture()&&"https".equals(req.getUrl().getScheme()))try{startActivity(new Intent(Intent.ACTION_VIEW,req.getUrl()));}catch(Exception ignored){}
                return true;
            }
            @Override public void onPageStarted(WebView view,String url,android.graphics.Bitmap favicon){
                if(!trusted(url)){stopNative();view.stopLoading();}
            }
            @Override public void onReceivedSslError(WebView view,android.webkit.SslErrorHandler handler,android.net.http.SslError error){handler.cancel();}
        });
        if(WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)){
            WebViewCompat.addWebMessageListener(web,"OrionNativeLocation",TrackingPolicy.ORIGINS,(view,message,source,isMainFrame,reply)->{
                if(!isMainFrame||!origin.equals(source.toString())||!trusted(view.getUrl()))return;
                try{
                    JSONObject m=new JSONObject(message.getData());String type=m.optString("type");
                    if("status".equals(type)){reply(reply,TrackingService.state);return;}
                    if("stop".equals(type)){stopNative();reply(reply,"stopped");return;}
                    if(!"start".equals(type)||!visible||!tenant.equals(m.optString("tenant"))||!TrackingPolicy.key(m.optString("sharing_key"))||!TrackingPolicy.csrf(m.optString("csrf"))){reply(reply,"denied");return;}
                    pending=new Pending(m.getString("sharing_key"),m.getString("csrf"),reply);
                    requestLocation();
                }catch(Exception e){reply(reply,"denied");}
            });
        }
        setContentView(web);web.loadUrl(portal);
    }
    private void reply(JavaScriptReplyProxy reply,String state){
        try{reply.postMessage(new JSONObject().put("state",state).toString());}catch(Exception ignored){}
    }
    private void requestLocation(){
        if(pending==null)return;
        ArrayList<String> missing=new ArrayList<>();
        if(checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED){
            missing.add(Manifest.permission.ACCESS_FINE_LOCATION);missing.add(Manifest.permission.ACCESS_COARSE_LOCATION);
        }
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED)missing.add(Manifest.permission.POST_NOTIFICATIONS);
        if(!missing.isEmpty()){
            reply(pending.reply,"permission");
            requestPermissions(missing.toArray(new String[0]),GPS_REQUEST);
        }else launchNative();
    }
    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(code==GPS_REQUEST){if(pending==null)return;
            if(checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED&&(Build.VERSION.SDK_INT<33||checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED))launchNative();
            else{reply(pending.reply,"denied");pending=null;}
        }
    }
    private void launchNative(){
        Pending p=pending;pending=null;if(p==null)return;
        if(!visible||web==null||!trusted(web.getUrl())){reply(p.reply,"denied");return;}
        try{
            Intent intent=new Intent(this,TrackingService.class).setAction(TrackingService.START);
            intent.putExtra("origin",origin).putExtra("tenant",tenant).putExtra("key",p.key).putExtra("csrf",p.csrf);
            startForegroundService(intent);reply(p.reply,"starting");
        }catch(Exception e){reply(p.reply,"denied");}
    }
    private void stopNative(){
        pending=null;
        if(TrackingService.running){Intent i=new Intent(this,TrackingService.class).setAction(TrackingService.STOP);startService(i);}
    }
    @Override protected void onResume(){super.onResume();visible=true;}
    @Override protected void onPause(){visible=false;super.onPause();}
    @Override public void onBackPressed(){
        new AlertDialog.Builder(this).setTitle("Sair da central?").setMessage("Ao sair, a coleta de GPS será encerrada. Para manter o GPS com o celular bloqueado, use o botão Início do Android.").setNegativeButton("Continuar",null).setPositiveButton("Sair",(d,w)->{stopNative();if(web!=null){web.destroy();web=null;}getPreferences(MODE_PRIVATE).edit().remove("portal").apply();showSetup();}).show();
    }
}
