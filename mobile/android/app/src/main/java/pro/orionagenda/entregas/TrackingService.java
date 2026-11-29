package pro.orionagenda.entregas;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.*;
import android.os.*;
import android.webkit.CookieManager;
import org.json.JSONObject;
import javax.net.ssl.HttpsURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.atomic.AtomicBoolean;

public final class TrackingService extends Service implements LocationListener {
    static final String START="pro.orionagenda.entregas.START",STOP="pro.orionagenda.entregas.STOP";
    static volatile boolean running=false; static volatile String state="stopped";
    private static final String CHANNEL="orion_tracking";
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final AtomicBoolean sending=new AtomicBoolean(false);
    private LocationManager manager;
    private volatile Session session;
    private long lastUpload;
    private static final class Session{
        final String origin,tenant,key,csrf;
        Session(String o,String t,String k,String c){origin=o;tenant=t;key=k;csrf=c;}
    }
    @Override public IBinder onBind(Intent i){return null;}
    @Override public int onStartCommand(Intent intent,int flags,int id){
        if(intent==null||STOP.equals(intent.getAction())){shutdown(true);return START_NOT_STICKY;}
        if(!START.equals(intent.getAction())){shutdown(false);return START_NOT_STICKY;}
        String o=intent.getStringExtra("origin"),t=intent.getStringExtra("tenant"),key=intent.getStringExtra("key"),csrf=intent.getStringExtra("csrf");
        if(o==null||!TrackingPolicy.ORIGINS.contains(o)||!TrackingPolicy.key(t)||!TrackingPolicy.key(key)||!TrackingPolicy.csrf(csrf)||checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED){shutdown(false);state="denied";return START_NOT_STICKY;}
        stopUpdates();session=new Session(o,t,key,csrf);lastUpload=0;
        NotificationManager nm=getSystemService(NotificationManager.class);nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Localização durante as entregas",NotificationManager.IMPORTANCE_LOW));
        PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,TrackingService.class).setAction(STOP),PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        PendingIntent open=PendingIntent.getActivity(this,2,new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP),PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        Notification n=new Notification.Builder(this,CHANNEL).setSmallIcon(pro.orionagenda.entregas.R.drawable.ic_orion).setContentTitle("Orion · GPS de entregas ativo").setContentText("Sua posição é compartilhada durante a disponibilidade.").setOngoing(true).setContentIntent(open).addAction(new Notification.Action.Builder(null,"Parar GPS",stop).build()).build();
        try{
            if(Build.VERSION.SDK_INT>=29)startForeground(220,n,ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);else startForeground(220,n);
            running=true;state="waiting";
            manager=getSystemService(LocationManager.class);
            boolean enabled=false;
            for(String provider:new String[]{LocationManager.GPS_PROVIDER,LocationManager.NETWORK_PROVIDER}){
                if(manager.isProviderEnabled(provider)){manager.requestLocationUpdates(provider,5000,0,this,Looper.getMainLooper());enabled=true;}
            }
            if(!enabled){shutdown(true);state="no-gps";}
        }catch(Exception e){shutdown(true);state="denied";}
        return START_NOT_STICKY;
    }
    @Override public void onLocationChanged(Location fix){
        Session current=session;
        if(current==null||!running||!TrackingPolicy.fix(fix.getLatitude(),fix.getLongitude(),fix.getAccuracy(),fix.getTime(),System.currentTimeMillis()))return;
        long now=SystemClock.elapsedRealtime();
        if(lastUpload!=0&&now-lastUpload<5000||!sending.compareAndSet(false,true))return;
        lastUpload=now;
        try{io.execute(()->{
            try{
                if(session!=current)return;
                JSONObject body=new JSONObject().put("sharing_key",current.key).put("latitude",fix.getLatitude()).put("longitude",fix.getLongitude()).put("observed_at",Instant.ofEpochMilli(fix.getTime()).toString());
                int code=send(current,"PUT",body);
                if(session!=current)return;
                if(code>=200&&code<300)state="active";
                else if(code==401||code==403||code==409)main.post(()->{if(session==current){shutdown(false);state="session-ended";}});
                else state="network";
            }catch(Exception ignored){if(session==current)state="network";}
            finally{sending.set(false);}
        });}catch(Exception e){sending.set(false);}
    }
    private int send(Session s,String method,JSONObject payload)throws Exception{
        String cookies=CookieManager.getInstance().getCookie(s.origin+"/");
        if(cookies==null||!cookies.contains("__Host-orion_session="))return 401;
        HttpsURLConnection c=(HttpsURLConnection)new URL(s.origin+"/api/v1/entregador/"+s.tenant+"/location").openConnection();
        c.setInstanceFollowRedirects(false);c.setConnectTimeout(6000);c.setReadTimeout(6000);c.setRequestMethod(method);
        c.setRequestProperty("Cookie",cookies);c.setRequestProperty("X-Orion-CSRF",s.csrf);c.setRequestProperty("Origin",s.origin);c.setRequestProperty("Content-Type","application/json");
        c.setRequestProperty("Cache-Control","no-store");c.setDoOutput(true);
        try{try(var out=c.getOutputStream()){out.write(payload.toString().getBytes(StandardCharsets.UTF_8));}return c.getResponseCode();}finally{c.disconnect();}
    }
    private void stopUpdates(){if(manager!=null)try{manager.removeUpdates(this);}catch(Exception ignored){}manager=null;}
    private void shutdown(boolean revoke){
        Session old=session;session=null;running=false;state="stopped";stopUpdates();
        if(revoke&&old!=null)try{io.execute(()->{try{send(old,"DELETE",new JSONObject().put("sharing_key",old.key));}catch(Exception ignored){}});}catch(Exception ignored){}
        stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();
    }
    @Override public void onProviderDisabled(String provider){
        if(manager!=null&&!manager.isProviderEnabled(LocationManager.GPS_PROVIDER)&&!manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)){shutdown(true);state="no-gps";}
    }
    @Override public void onProviderEnabled(String provider){}
    @Override public void onTaskRemoved(Intent intent){shutdown(true);super.onTaskRemoved(intent);}
    @Override public void onDestroy(){session=null;running=false;stopUpdates();io.shutdown();super.onDestroy();}
}
