package pro.orionagenda.entregas;
import org.junit.Test;
import static org.junit.Assert.*;
public class TrackingPolicyTest {
  static final String T="10000000-0000-4000-8000-000000000001";
  @Test public void trustedOrigins(){
    assertEquals(T,TrackingPolicy.portalTenant("https://orionagenda.pro/entregador/"+T+"/"));
    assertNull(TrackingPolicy.portalTenant("https://orionagenda.pro.evil.test/entregador/"+T+"/"));
    assertNull(TrackingPolicy.portalTenant("https://orionagenda.pro@evil.test/entregador/"+T+"/"));
    assertNull(TrackingPolicy.portalTenant("http://orionagenda.pro/entregador/"+T+"/"));
    assertNull(TrackingPolicy.portalTenant("https://orionagenda.pro/entregador/"+T+"/?next=evil"));
    assertNull(TrackingPolicy.portalTenant("https://orionagenda.pro/entregador/"+T+"/#token"));
  }
  @Test public void rejectsBadFixes(){
    long now=1700000000000L;
    assertTrue(TrackingPolicy.fix(-20,-54,10,now,now));
    assertFalse(TrackingPolicy.fix(-20,-54,151,now,now));
    assertFalse(TrackingPolicy.fix(-20,-54,10,now-26000,now));
    assertFalse(TrackingPolicy.fix(-20,-54,10,now+11000,now));
    assertFalse(TrackingPolicy.fix(Double.NaN,-54,10,now,now));
  }
}
