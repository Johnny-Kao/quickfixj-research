package quickfix;

import org.junit.Test;

import java.net.InetAddress;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;

public class ResearchConfiguredAddressContractTest {
    @Test
    public void standardConfiguredAddressesArePreserved() throws Exception {
        String[] configured = {"192.0.2.10", "198.51.100.20", "2001:db8::1"};
        Set<InetAddress> expected = new HashSet<>();
        for (String address : configured) {
            expected.add(InetAddress.getByName(address));
        }
        Set<InetAddress> actual = SessionSettings.parseRemoteAddresses(String.join(",", Arrays.asList(configured)));
        assertEquals(expected, actual);
        assertFalse(actual.contains(InetAddress.getByName("203.0.113.30")));
    }
}
