// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.qr;

import android.content.Context;
import android.hardware.Camera;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.WindowManager;
import java.util.List;
import java.util.function.Consumer;

/**
 * The picture of the back camera with a reader of QR codes. Frames stay in memory and are overwritten.
 *
 * The older camera interface of Android is used on purpose. It gives grey frames in one array, turns
 * the preview with one call and still works on every phone, while the newer one needs several times
 * more code for the same picture. There is no reader of codes in Android without Google services, so
 * QrReader does that part.
 */
@SuppressWarnings("deprecation")
public final class CodeCamera implements SurfaceHolder.Callback {
    private static final int POINTS = 1280 * 720; // more only slows down a cheap phone
    private final SurfaceView view;
    private final Consumer<String> found;
    private final Runnable broken;
    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile HandlerThread thread;
    private Handler worker;
    private volatile Camera camera;
    private int width, height;

    /** `found` gets every text that was read, also the same one again. Both run on the main thread. */
    public CodeCamera(SurfaceView view, Consumer<String> found, Runnable broken) {
        this.view = view;
        this.found = found;
        this.broken = broken;
        view.getHolder().addCallback(this);
    }

    @Override public void surfaceCreated(SurfaceHolder holder) { }

    @Override public void surfaceChanged(SurfaceHolder holder, int format, int wide, int high) {
        close();
        if (holder.getSurface() != null) open(holder);
    }

    @Override public void surfaceDestroyed(SurfaceHolder holder) { close(); }

    private void open(SurfaceHolder holder) {
        HandlerThread next = new HandlerThread("camera");
        next.start();
        thread = next;
        worker = new Handler(next.getLooper());
        int rotation = ((WindowManager) view.getContext().getSystemService(Context.WINDOW_SERVICE)).getDefaultDisplay().getRotation();
        worker.post(() -> {
            try {
                int back = 0;
                Camera.CameraInfo info = new Camera.CameraInfo();
                for (int id = Camera.getNumberOfCameras() - 1; id >= 0; id--) {
                    Camera.getCameraInfo(id, info);
                    if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) back = id;
                }
                Camera.getCameraInfo(back, info);
                Camera opened = Camera.open(back);
                camera = opened;
                Camera.Parameters settings = opened.getParameters();
                Camera.Size size = suited(settings.getSupportedPreviewSizes());
                settings.setPreviewSize(size.width, size.height);
                List<String> modes = settings.getSupportedFocusModes();
                for (String mode : new String[]{Camera.Parameters.FOCUS_MODE_AUTO, Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO,
                        Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE}) if (modes != null && modes.contains(mode)) settings.setFocusMode(mode);
                opened.setParameters(settings);
                width = size.width;
                height = size.height;
                opened.setDisplayOrientation(turn(info, rotation));
                opened.setPreviewDisplay(holder);
                // NV21: the first width * height bytes are the grey picture.
                opened.setPreviewCallbackWithBuffer(this::look);
                opened.addCallbackBuffer(new byte[width * height * 3 / 2]);
                opened.startPreview();
            } catch (Exception unavailable) { // used by another app, switched off by a policy, or none
                release();
                if (thread == next) main.post(broken); // not when the page has gone meanwhile
            }
        });
    }

    static int turn(Camera.CameraInfo info, int rotation) {
        int degrees = rotation == Surface.ROTATION_90 ? 90 : rotation == Surface.ROTATION_180 ? 180 : rotation == Surface.ROTATION_270 ? 270 : 0;
        if (info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT) return (360 - (info.orientation + degrees) % 360) % 360;
        return (info.orientation - degrees + 360) % 360;
    }

    /** The largest picture within the limit, in the shape of the preview (4 to 3) unless that one is tiny. */
    private static Camera.Size suited(List<Camera.Size> sizes) {
        Camera.Size shaped = largest(sizes, true);
        return shaped != null && shaped.width * shaped.height >= 640 * 480 ? shaped : largest(sizes, false);
    }

    private static Camera.Size largest(List<Camera.Size> sizes, boolean shaped) {
        Camera.Size best = null;
        for (Camera.Size size : sizes) {
            if (shaped && size.width * 3 != size.height * 4) continue;
            int points = size.width * size.height, known = best == null ? 0 : best.width * best.height;
            if (best == null || points <= POINTS && (known > POINTS || points > known) || known > POINTS && points < known) best = size;
        }
        return best;
    }

    /** One frame at a time: the next one is filled only after this one was read. */
    private void look(byte[] frame, Camera source) {
        if (frame == null || source != camera) return;
        String text;
        try { text = QrReader.read(frame, width, height, width); }
        catch (RuntimeException odd) { text = null; }
        String result = text;
        if (result != null) main.post(() -> { if (camera == source) found.accept(result); });
        if (source == camera) source.addCallbackBuffer(frame);
    }

    private void release() {
        Camera last = camera;
        camera = null;
        if (last == null) return;
        try {
            last.setPreviewCallbackWithBuffer(null);
            last.stopPreview();
        } catch (RuntimeException ended) { /* The camera is gone already. */ }
        last.release();
    }

    /** The page is gone. A later surface must not open the camera again. */
    public void end() {
        view.getHolder().removeCallback(this);
        main.removeCallbacksAndMessages(null);
        close();
    }

    /** Waits for the end, because the next page or app may need the camera at once. */
    private void close() {
        HandlerThread last = thread;
        if (last == null) return;
        thread = null;
        worker.post(this::release);
        last.quitSafely();
        try { last.join(1_500); }
        catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); }
    }
}
