package quickfix.mina;

import org.junit.Test;
import quickfix.Session;
import quickfix.SessionID;
import static org.junit.Assert.*;
import static org.mockito.Mockito.*;

public class DispatcherCoverageProbeTest {
    @Test
    public void duplicateEndOfStreamIsIgnored() {
        Session session = mock(Session.class);
        when(session.getSessionID()).thenReturn(new SessionID("FIX.4.2", "COVERAGE", "PROBE"));
        ThreadPerSessionEventHandlingStrategy strategy =
                new ThreadPerSessionEventHandlingStrategy(null, 42);
        ThreadPerSessionEventHandlingStrategy.MessageDispatchingThread dispatcher =
                strategy.createDispatcherThread(session);
        dispatcher.stopDispatcher();
        assertEquals(1, dispatcher.getQueueSize());
        dispatcher.stopDispatcher();
        assertEquals(1, dispatcher.getQueueSize());
        assertTrue(dispatcher.isStopped());
    }
}
