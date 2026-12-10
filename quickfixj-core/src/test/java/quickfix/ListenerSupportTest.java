/*******************************************************************************
 * Copyright (c) quickfixengine.org  All rights reserved.
 *
 * This file is part of the QuickFIX FIX Engine
 *
 * This file may be distributed under the terms of the quickfixengine.org
 * license as defined by quickfixengine.org and appearing in the file
 * LICENSE included in the packaging of this file.
 *
 * This file is provided AS IS with NO WARRANTY OF ANY KIND, INCLUDING
 * THE WARRANTY OF DESIGN, MERCHANTABILITY AND FITNESS FOR A
 * PARTICULAR PURPOSE.
 *
 * See http://www.quickfixengine.org/LICENSE for licensing information.
 *
 * Contact ask@quickfixengine.org if any conditions of this licensing
 * are not clear to you.
 ******************************************************************************/

package quickfix;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Observable;
import java.util.Observer;

import org.junit.Test;
import static org.junit.Assert.*;

public class ListenerSupportTest {
    private static class ObserverForTest implements Observer {
        public Object arg;

        public void update(Observable o, Object arg) {
            this.arg = arg;
        }
    }

    @Test
    public void testMulticasting() throws Exception {
        ListenerSupport support = new ListenerSupport(Observer.class);
        ObserverForTest observer = new ObserverForTest();
        support.addListener(observer);
        ((Observer) support.getMulticaster()).update(new Observable(), "FOO");

        assertEquals("FOO", observer.arg);

        support.removeListener(observer);
        ((Observer) support.getMulticaster()).update(new Observable(), "BAR");

        // No change
        assertEquals("FOO", observer.arg);
    }

    @Test
    public void testLogonNotificationIsDeliveredToRegisteredListeners() {
        ListenerSupport support = new ListenerSupport(SessionStateListener.class);
        SessionID sessionID = new SessionID("FIX.4.4", "SENDER", "TARGET");
        List<SessionID> first = new ArrayList<>();
        List<SessionID> second = new ArrayList<>();
        SessionStateListener firstListener = new SessionStateListener() {
            @Override
            public void onLogon(SessionID id) {
                first.add(id);
            }
        };
        SessionStateListener secondListener = new SessionStateListener() {
            @Override
            public void onLogon(SessionID id) {
                second.add(id);
            }
        };
        support.addListener(firstListener);
        support.addListener(secondListener);
        SessionStateListener multicaster = (SessionStateListener) support.getMulticaster();
        multicaster.onLogon(sessionID);
        assertEquals(Collections.singletonList(sessionID), first);
        assertEquals(Collections.singletonList(sessionID), second);

        support.removeListener(firstListener);
        multicaster.onLogon(sessionID);
        assertEquals(1, first.size());
        assertEquals(2, second.size());
    }
}
