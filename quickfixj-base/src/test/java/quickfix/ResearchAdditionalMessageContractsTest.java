package quickfix;

import org.junit.Test;
import static org.junit.Assert.*;

public class ResearchAdditionalMessageContractsTest {
    @Test
    public void copyPreservesOriginalGroupAndSerializedMessage() throws Exception {
        Message original = new Message();
        original.getHeader().setString(8, "FIX.4.4");
        original.getHeader().setString(35, "E");
        Group group = new Group(73, 11);
        group.setString(11, "A");
        original.addGroup(group);
        String before = original.toString();
        Message copy = (Message) original.clone();
        Group extra = new Group(73, 11);
        extra.setString(11, "B");
        copy.addGroup(extra);
        assertEquals(1, original.getInt(73));
        assertEquals(2, copy.getInt(73));
        assertEquals(before, original.toString());
        assertEquals("A", original.getGroup(1, new Group(73, 11)).getString(11));
    }
}
