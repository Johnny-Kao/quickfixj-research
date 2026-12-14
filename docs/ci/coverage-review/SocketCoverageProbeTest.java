package quickfix.mina;

import org.apache.mina.core.session.IoSession;
import org.junit.Test;
import quickfix.*;
import java.io.IOException;
import java.util.Properties;
import static org.mockito.Mockito.*;

public class SocketCoverageProbeTest {
    @Test
    public void socketExceptionStates() throws Exception {
        AbstractIoHandler handler = new AbstractIoHandler(new SessionSettings(),
                new NetworkingOptions(new Properties()), mock(EventHandlingStrategy.class)) {
            @Override protected void processMessage(IoSession session, Message message) {}
        };
        IoSession io = mock(IoSession.class);
        Session session = mock(Session.class);
        when(io.getAttribute(SessionConnector.QF_SESSION)).thenReturn(null);
        handler.exceptionCaught(io, new IOException("no session"));
        verify(io).closeOnFlush();
        when(io.getAttribute(SessionConnector.QF_SESSION)).thenReturn(session);
        when(session.isEnabled()).thenReturn(false);
        handler.exceptionCaught(io, new IOException("disabled"));
        verify(session).disconnect(contains("Socket ("), eq(true));
        when(session.isEnabled()).thenReturn(true);
        handler.exceptionCaught(io, new IOException("enabled"));
        verify(session).disconnect(contains("Socket exception ("), eq(true));
        verify(io, times(3)).setAttribute(SessionConnector.QFJ_RESET_IO_CONNECTOR, Boolean.TRUE);
    }
}
