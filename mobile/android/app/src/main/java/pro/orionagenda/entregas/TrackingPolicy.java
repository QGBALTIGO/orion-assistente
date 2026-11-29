package pro.orionagenda.entregas;
import java.net.URI;
import java.util.Set;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Collections;
import java.util.UUID;
final class TrackingPolicy {
    static final Set<String> ORIGINS=Collections.unmodifiableSet(new HashSet<>(Arrays.asList("https://orionagenda.pro","https://orion-assistente-production.up.railway.app")));
    static final String PORTAL_PATTERN="/entregador/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/?";
    static String origin(String value) {
        try {
            URI u=URI.create(value);String o="https://"+u.getHost();
            if(!"https".equals(u.getScheme())||u.getRawUserInfo()!=null||u.getPort()!=-1||!ORIGINS.contains(o))return null;
            return o;
        }catch(Exception e){return null;}
    }
    static String portalTenant(String url) {
        try {
            URI u=URI.create(url);
            if(origin(url)==null||u.getRawFragment()!=null||u.getRawPath()==null||!u.getRawPath().matches(PORTAL_PATTERN))return null;
            String q=u.getRawQuery();if(q!=null&&!q.equals("primeiro-acesso=1"))return null;
            return UUID.fromString(u.getPath().split("/")[2]).toString();
        }catch(Exception e){return null;}
    }
    static boolean key(String value){try{return UUID.fromString(value).toString().equals(value);}catch(Exception e){return false;}}
    static boolean csrf(String value){return value!=null&&value.matches("[A-Za-z0-9_-]{16,128}");}
    static boolean fix(double latitude,double longitude,float accuracy,long observed,long now) {
        return Double.isFinite(latitude)&&Double.isFinite(longitude)&&Float.isFinite(accuracy)&&Math.abs(latitude)<=90&&Math.abs(longitude)<=180&&accuracy>=0&&accuracy<=150&&observed>=now-25000&&observed<=now+10000;
    }
}
