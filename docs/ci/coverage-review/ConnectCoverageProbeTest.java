package quickfix.mina.initiator;

import org.apache.mina.core.service.IoConnector;
import org.junit.Test;
import quickfix.*;
import quickfix.mina.*;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.net.InetSocketAddress;
import java.net.SocketAddress;
import java.util.Properties;
import java.util.concurrent.ScheduledExecutorService;
import static org.junit.Assert.*;
import static org.mockito.Mockito.*;

public class ConnectCoverageProbeTest {
    @Test
    public void synchronousConnectFailure() throws Exception {
        Session session = mock(Session.class);
        Log log = mock(Log.class);
        SessionStateListener listener = mock(SessionStateListener.class);
        SessionID id = new SessionID("FIX.4.2", "COVERAGE", "PROBE");
        when(session.getLog()).thenReturn(log);
        when(session.getSessionID()).thenReturn(id);
        when(session.getStateListener()).thenReturn(listener);
        SocketAddress address = new InetSocketAddress("127.0.0.1", 5001);
        IoSessionInitiator initiator = new IoSessionInitiator(session,
                new SocketAddress[]{address}, null, HostResolutionStrategy.WITHOUT_REVERSE_DNS,
                1, new int[]{1}, mock(ScheduledExecutorService.class), new SessionSettings(),
                new NetworkingOptions(new Properties()), mock(EventHandlingStrategy.class),
                null, false, null, null, "5", "127.0.0.1", -1, null, null, null, null);
        Field reconnect = IoSessionInitiator.class.getDeclaredField("reconnectTask");
        reconnect.setAccessible(true);
        Object task = reconnect.get(initiator);
        Field connectorField = task.getClass().getDeclaredField("ioConnector");
        connectorField.setAccessible(true);
        IoConnector original = (IoConnector) connectorField.get(task);
        IoConnector stub = mock(IoConnector.class);
        when(stub.connect(any(SocketAddress.class))).thenThrow(new IllegalStateException("controlled connection failure"));
        try {
            connectorField.set(task, stub);
            Method connect = task.getClass().getDeclaredMethod("connect");
            connect.setAccessible(true);
            connect.invoke(task);
            verify(stub).connect(any(SocketAddress.class));
            verify(listener).onConnectException(eq(id), any(Exception.class));
            verify(log).onErrorEvent(contains("controlled connection failure"));
        } finally {
            connectorField.set(task, original);
            initiator.stop();
        }
    }
}
