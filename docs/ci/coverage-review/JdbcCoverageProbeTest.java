package quickfix;

import org.junit.Test;
import java.sql.Connection;
import static org.junit.Assert.*;

public class JdbcCoverageProbeTest {
    @Test
    public void missingTables() throws Exception {
        try (Connection connection = JdbcTestSupport.getConnection()) {
            JdbcTestSupport.dropTable(connection, "event_log");
            JdbcTestSupport.dropTable(connection, "messages_log");
            SessionTest existing = new SessionTest();
            existing.setUp();
            existing.testSessionRegisteredCorrectly();
        }
    }

    @Test
    public void initializedTables() throws Exception {
        try (Connection connection = JdbcTestSupport.getConnection()) {
            new JdbcLogTest().initializeTableDefinitions(connection);
            SessionTest existing = new SessionTest();
            existing.setUp();
            existing.testSessionRegisteredCorrectly();
        }
    }
}
