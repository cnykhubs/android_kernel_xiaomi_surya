package org.lineageos.aperture;

/** JVM-only state machine test, not an Android lifecycle or HAL test. */
public final class CameraHandoffHostTest {
    private static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) {
        Object first = new Object(), second = new Object();
        int[] calls = {0};
        Runnable waiter = () -> calls[0]++;
        check(CameraHandoff.isIdle());
        CameraHandoff.beginOpen();
        CameraHandoff.awaitIdle(waiter);
        check(calls[0] == 0 && !CameraHandoff.isIdle());
        CameraHandoff.opened(first);
        check(calls[0] == 0 && !CameraHandoff.isIdle());
        CameraHandoff.closed(first);
        check(calls[0] == 1 && CameraHandoff.isIdle());
        CameraHandoff.beginOpen();
        CameraHandoff.awaitIdle(waiter);
        CameraHandoff.cancel(waiter);
        CameraHandoff.openFailed();
        check(calls[0] == 1 && CameraHandoff.isIdle());
        CameraHandoff.beginOpen();
        CameraHandoff.opened(second);
        boolean refused = false;
        try { CameraHandoff.beginOpen(); } catch (IllegalStateException e) { refused = true; }
        check(refused);
        CameraHandoff.awaitIdle(waiter);
        CameraHandoff.awaitIdle(waiter); // duplicate must not call twice
        CameraHandoff.closed(second);
        check(calls[0] == 2);
        CameraHandoff.awaitIdle(waiter);
        check(calls[0] == 3);
    }
}
