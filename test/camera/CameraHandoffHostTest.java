package org.lineageos.aperture;

/** JVM-only state machine test, not an Android lifecycle or HAL test. */
public final class CameraHandoffHostTest {
    private static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) {
        Object first = new Object(), second = new Object(), third = new Object();
        int[] calls = {0};
        Runnable waiter = () -> calls[0]++;
        check(CameraHandoff.isIdle());
        CameraHandoff.Open a = CameraHandoff.beginOpen();
        CameraHandoff.awaitIdle(waiter);
        check(calls[0] == 0 && !CameraHandoff.isIdle());
        CameraHandoff.opened(first, a);
        check(calls[0] == 0 && !CameraHandoff.isIdle());
        CameraHandoff.closed(first);
        check(calls[0] == 1 && CameraHandoff.isIdle());
        CameraHandoff.Open b = CameraHandoff.beginOpen();
        CameraHandoff.awaitIdle(waiter);
        CameraHandoff.cancel(waiter);
        CameraHandoff.openFailed(b);
        check(calls[0] == 1 && CameraHandoff.isIdle());
        CameraHandoff.Open c = CameraHandoff.beginOpen();
        CameraHandoff.opened(second, c);
        boolean refused = false;
        try { CameraHandoff.beginOpen(); } catch (IllegalStateException e) { refused = true; }
        check(refused);
        CameraHandoff.awaitIdle(waiter);
        CameraHandoff.awaitIdle(waiter); // duplicate must not call twice
        CameraHandoff.closed(second);
        check(calls[0] == 2);
        CameraHandoff.awaitIdle(waiter);
        check(calls[0] == 3);

        // Regression: onClosed delivered before a late onDisconnected/onError for the
        // same device. The late callback re-reports 'opened' and calls close() again,
        // which the framework ignores because closing already started; the identity
        // must not be tracked again or the gate stays busy forever.
        CameraHandoff.Open d = CameraHandoff.beginOpen();
        CameraHandoff.opened(third, d);
        CameraHandoff.closed(third);
        check(CameraHandoff.isIdle());
        CameraHandoff.opened(third, d);
        check(CameraHandoff.isIdle());
        CameraHandoff.awaitIdle(waiter);
        check(calls[0] == 4);
        CameraHandoff.closed(third);
        check(CameraHandoff.isIdle());

        // A stale open handle must not clear a newer attempt's 'opening' state.
        CameraHandoff.Open old = CameraHandoff.beginOpen();
        CameraHandoff.openFailed(old);
        CameraHandoff.Open fresh = CameraHandoff.beginOpen();
        CameraHandoff.openFailed(old);
        check(!CameraHandoff.isIdle());
        CameraHandoff.opened(second, old);
        check(!CameraHandoff.isIdle());
        CameraHandoff.closed(second);
        check(!CameraHandoff.isIdle()); // 'fresh' is still the pending open
        CameraHandoff.openFailed(fresh);
        check(CameraHandoff.isIdle());

        // Closed identities are bounded; forgetting an old identity must not
        // make the state machine stuck.
        Object[] many = new Object[40];
        for (int i = 0; i < many.length; i++) {
            many[i] = new Object();
            CameraHandoff.Open open = CameraHandoff.beginOpen();
            CameraHandoff.opened(many[i], open);
            CameraHandoff.closed(many[i]);
        }
        check(CameraHandoff.isIdle());
    }
}
