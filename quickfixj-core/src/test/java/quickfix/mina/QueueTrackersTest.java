package quickfix.mina;

import org.junit.Test;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.ArrayBlockingQueue;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

public class QueueTrackersTest {
    @Test
    public void testDefaultDrainReportsTransferredElements() throws InterruptedException {
        ArrayBlockingQueue<Integer> queue = new ArrayBlockingQueue<>(4);
        QueueTracker<Integer> tracker = QueueTrackers.newDefaultQueueTracker(queue);
        List<Integer> destination = new ArrayList<>();

        assertEquals(0, tracker.drainTo(destination));
        tracker.put(1);
        tracker.put(2);
        assertEquals(2, tracker.drainTo(destination));
        assertEquals(Arrays.asList(1, 2), destination);
        assertTrue(queue.isEmpty());
        assertEquals(0, tracker.drainTo(destination));
    }
}
