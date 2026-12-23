// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;

/** Coordinates in hundredths of the lens radius. The label is a real, scalable text view. */
public final class ConnectView extends FrameLayout {
    static final int PAD_DP = 32;
    private static final Shader.TileMode CLAMP = Shader.TileMode.CLAMP;
    private final Ui ui;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Shader face, rim, gleam, reflected, glow, filled, amber, warm, arc;
    private final LinearLayout words;
    private final ImageView glyph;
    private final TextView label;
    private float letters; // pixels, before fit() makes them smaller
    private final Runnable frame = this::invalidate;
    private int diameter;
    private Model.State state;
    private boolean active, visible, two;
    private float fraction, fromFraction, startLight, startWarm, startRing, light, heat, ring, shown;
    private long began, counted, last, pressedAt = -1000;
    private float size = 1, velocity;
    private float previousCenter, previousDiameter;

    @Override protected void onLayout(boolean changed, int left, int top, int right, int bottom) {
        super.onLayout(changed,left,top,right,bottom);
        if (previousDiameter <= 0) return;
        float ratio = previousDiameter / Math.max(1,getHeight()-ui.dp(PAD_DP));
        previousDiameter = 0;
        if (!active || !Ui.motion()) return;
        setTranslationY(previousCenter - (top + bottom)*.5f);
        setScaleX(ratio);
        setScaleY(ratio);
        animate().translationY(0).scaleX(1).scaleY(1).setInterpolator(Ui.EASE).setDuration(240).start();
    }

    public ConnectView(Ui ui, Runnable press) {
        super(ui.activity);
        this.ui = ui;
        setWillNotDraw(false);
        setFocusable(true);
        setFocusedByDefault(true);
        setDefaultFocusHighlightEnabled(false); // Remote draws a ring around the lens, not a box
        setFilterTouchesWhenObscured(true);
        setOnClickListener(v -> {
            if (state == Model.State.CONNECTED || state == Model.State.WEAK) Haptics.off(this);
            else Haptics.connect(this);
            press.run();
        });
        words = ui.column(null);
        words.setGravity(Gravity.CENTER);
        words.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        glyph = new ImageView(getContext());
        words.addView(glyph);
        label = ui.type(words,"",24,760);
        label.setGravity(Gravity.CENTER);
        addView(words,new LayoutParams(-2,-2,Gravity.CENTER));
        p.setStrokeCap(Paint.Cap.ROUND);
        float[] stops = {0,.58f,.86f,.975f,1};
        face = new RadialGradient(0,0,100,ui.dark ?
            new int[]{0xFF041317,0xFF082120,0xFF16403D,0xFF367369,0xFF1D5148} :
            new int[]{0xFFFFFFFF,0xFFF6FAFA,0xFFDDEAEA,0xFFBCD2D0,0xFF7EA29D},stops,CLAMP);
        filled = new RadialGradient(0,7,102,ui.dark ? new int[]{0xFF004732,0xFF00774D,0xFF00915D,0xFF20F79F,0xFF90FFDA} : new int[]{0xFF0A9468,0xFF08805A,0xFF06704E,0xFF35C595,0xFFC6F2E1},new float[]{0,.62f,.86f,.975f,1},CLAMP);
        amber = new RadialGradient(0,5,100,new int[]{0xFF45281C,0xFF64391A,0xFFB56612,0xFFFFAA32,0xFFFFDE8B},stops,CLAMP);
        gleam = new RadialGradient(-68,-87,110,new int[]{0xFFFFFFFF,0x90D3FFF7,0x2CBAF6EE,0x00CFFFFF},
            new float[]{0,.27f,.63f,1},CLAMP);
        reflected = new RadialGradient(61,86,82,new int[]{0xEAFFFFFF,0x63C1FFF1,0x00BDFEF5},null,CLAMP);
        rim = new SweepGradient(0,0,new int[]{0x605CA199,0xFFFFFFFF,0xB357E5C2,0x6681AFB2,0xFFFFFFFF,0x7490EEDC,0x605CA199},
            new float[]{0,.16f,.26f,.47f,.66f,.83f,1});
        glow = halo(ui.dark ? 0xFF00FFA2 : 0xFF6FD9B2);
        warm = halo(0xFFFFA323);
        arc = new SweepGradient(0,0,new int[]{0xFF3EFFC3,0xFF00ED96,0xFF88FFE0,0xFF3EFFC3},null);
    }

    private static Shader halo(int color) {
        return new RadialGradient(0,0,140,new int[]{color,color,color & 0x69FFFFFF,color & 0x00FFFFFF},
            new float[]{0,.65f,.76f,1},CLAMP);
    }

    @Override public CharSequence getAccessibilityClassName() {
        return state == Model.State.SEARCHING ? TextView.class.getName() : Button.class.getName();
    }

    public void active(boolean value) {
        active = value;
        removeCallbacks(frame);
        if (active) invalidate();
    }

    @Override public void onVisibilityAggregated(boolean shown) {
        super.onVisibilityAggregated(shown);
        visible = shown;
        removeCallbacks(frame);
        if (shown) invalidate();
    }

    @Override protected void onDetachedFromWindow() {
        removeCallbacks(frame);
        animate().cancel();
        super.onDetachedFromWindow();
    }

    public void show(Model.State next, float value, int dp) {
        long now = SystemClock.uptimeMillis();
        boolean pair = Shield.doubled(ui.activity);
        if (next != state || diameter != ui.dp(dp) || two != pair) {
            two = pair;
            boolean animate = state != null && isLaidOut() && Ui.motion();
            if (animate) {
                animate().cancel();
                previousCenter = getY()+getHeight()*.5f;
                previousDiameter = getScaleX()*(getHeight()-ui.dp(PAD_DP));
            }
            startLight = light;
            startWarm = heat;
            startRing = ring;
            began = animate ? now : now - 500;
            diameter = ui.dp(dp);
            boolean search = next == Model.State.SEARCHING;
            boolean connected = next == Model.State.CONNECTED || next == Model.State.WEAK;
            if (search && state != next) fraction = shown = 0;
            state = next;
            String title = search ? Shield.sealed(ui.activity) ? Lang.t("seal_finding") : pair ? Lang.t("guard_finding") : Face.word("home_connecting") : Lang.t(connected ? "disconnect" : "connect");
            int color = connected || ui.dark ? Color.WHITE : ui.text();
            int icon = ui.dp(ui.large() ? 38 : connected ? (ui.low() ? 40 : 48) : search ? 44 : (ui.low() ? 48 : 58));
            glyph.setImageDrawable(ui.icon(search ? "find" : "power",60,color));
            glyph.setLayoutParams(new LinearLayout.LayoutParams(icon,icon));
            label.setTextColor(color);
            float baseSize = ui.large() ? 17 : connected ? (ui.low() ? 19 : 21) : search ? 18 : (ui.low() ? 22 : 24);
            float fontScale = ui.activity.getResources().getConfiguration().fontScale;
            if (!ui.large() && fontScale > 1.15f) baseSize /= Math.max(1f, fontScale / 1.15f);
            label.setTextSize(baseSize);
            letters = label.getTextSize();
            label.setPadding(0,ui.dp(8),0,0);
            label.setText(title);
            label.setMaxWidth(search && !ui.large() ? ui.dp(132) : diameter);
            setClickable(!search);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
            setFocusable(!search);
            setContentDescription(title);
            if (animate) {
                words.animate().cancel();
                words.setAlpha(.45f);
                words.setScaleX(.95f);
                words.setScaleY(.95f);
                words.animate().alpha(1f).scaleX(1f).scaleY(1f).setInterpolator(Ui.EASE).setDuration(180).start();
            }
            requestLayout();
        }
        if (fraction != value) {
            counted = now;
            fromFraction = shown;
            fraction = Math.max(0,Math.min(1,value));
        }
        invalidate();
    }

    /** A word never breaks in the middle: the letters get smaller until the longest one fits between the rims. */
    private void fit(int room) {
        if (letters <= 0) return;
        android.text.TextPaint paint = new android.text.TextPaint(label.getPaint());
        paint.setTextSize(letters);
        float widest = 0;
        for (String word : label.getText().toString().split("\\s+")) widest = Math.max(widest, paint.measureText(word));
        float size = widest > room - ui.dp(4) ? letters * (room - ui.dp(4)) / widest : letters;
        if (Math.abs(size - label.getTextSize()) > .5f) label.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, size);
    }

    @Override protected void onMeasure(int w, int h) {
        int width = MeasureSpec.getSize(w);
        int d = Math.min(width-ui.dp(24),diameter);
        int max = Math.round(d * .76f);
        fit(max);
        words.measure(MeasureSpec.makeMeasureSpec(max,MeasureSpec.EXACTLY),MeasureSpec.makeMeasureSpec(0,MeasureSpec.UNSPECIFIED));
        int height = Math.max(d, Math.round(words.getMeasuredHeight() * 1.35f));
        setMeasuredDimension(width,height+ui.dp(PAD_DP));
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN && isClickable()) {
            if (Math.hypot(e.getX()-getWidth()/2f,e.getY()-getHeight()/2f) > (getHeight()-ui.dp(PAD_DP - 10))/2f) return false;
            pressedAt = SystemClock.uptimeMillis();
            velocity = -.15f;
        }
        invalidate();
        return super.onTouchEvent(e);
    }

    private static float ease(long ms, int duration) {
        return Ui.EASE.getInterpolation(Math.min(1,Math.max(0,ms/(float)duration)));
    }

    private void brush(Shader shader,int color,float alpha,float width) {
        p.setShader(shader);
        p.setColor(color);
        p.setAlpha(Math.round(Math.max(0,Math.min(1,alpha)) * Color.alpha(color)));
        p.setStyle(width > 0 ? Paint.Style.STROKE : Paint.Style.FILL);
        p.setStrokeWidth(width);
    }

    private void disk(Canvas c, int r, Shader shader, float a) {
        if (a <= 0) return;
        brush(shader,Color.WHITE,a,0);
        c.drawCircle(0,0,r,p);
    }

    @Override protected void onDraw(Canvas c) {
        if (state == null) return;
        long now = SystemClock.uptimeMillis();
        boolean motion = Ui.motion();
        float blend = motion ? ease(now-began,240) : 1;
        float track = motion ? ease(now-counted,220) : 1;
        shown = fromFraction + (fraction-fromFraction)*track;
        light = startLight*(1-blend)+(state == Model.State.CONNECTED ? blend : 0);
        heat = startWarm*(1-blend)+(state == Model.State.WEAK ? blend : 0);
        ring = startRing*(1-blend)+(state == Model.State.SEARCHING ? blend : 0);
        float time = motion ? (now % 120000) * .001f : 0;
        float goal = motion && isPressed() ? .97f : 1;
        float dt = Math.min(50,now-last)*.0005f;
        last = now;
        for (int i=0; i<2; i++) {
            velocity += (420*(goal-size)-26*velocity)*dt;
            size += velocity*dt;
        }
        if (!motion || Math.abs(goal-size)<.0001f && Math.abs(velocity)<.001f) { size=goal; velocity=0; }
        words.setScaleX(size);
        words.setScaleY(size);
        c.save();
        c.translate(getWidth()/2f,getHeight()/2f);
        float scale = Math.min(getWidth()-ui.dp(24),getHeight()-ui.dp(PAD_DP))/200f;
        c.scale(scale*size,scale*size);
        float idle = 1-light-heat;
        disk(c,140,glow,.15f*idle + .72f*light + .16f*ring);
        disk(c,140,warm,heat*.74f);
        disk(c,100,face,1);
        if (light > 0) {
            c.save();
            float level = 100 - 200*light;
            if (light < 1) {
                fill.rewind();
                fill.moveTo(-100,level);
                fill.cubicTo(-28,level+16,30,level-16,100,level);
                fill.lineTo(100,100);
                fill.lineTo(-100,100);
                fill.close();
                c.clipPath(fill);
            }
            disk(c,100,filled,Math.min(1,light*2));
            c.restore();
        }
        disk(c,100,amber,heat);
        disk(c,93,gleam,.93f*idle+.14f);
        disk(c,93,reflected,.89f*idle);
        brush(rim,Color.WHITE,1,.9f);
        c.drawCircle(0,0,99.5f,p);
        brush(rim,Color.WHITE,idle,.62f);
        c.drawCircle(0,0,93,p);
        brush(null,Color.WHITE,light+heat,1.25f);
        c.drawCircle(0,0,99,p);
        if (ring > 0) progress(c,time);
        if (isPressed()) {
            brush(null,ui.dark ? 0x22FFFFFF : 0x18042E22,1f,0);
            c.drawCircle(0,0,99f,p);
        }
        if (motion && now-pressedAt<240) {
            float t = ease(now-pressedAt,240);
            brush(null,Color.WHITE,1-t,2-t);
            c.drawCircle(0,0,6+109*t,p);
        }
        c.restore();
        removeCallbacks(frame);
        boolean busy = ring > .001f || blend < 1f || Math.abs(shown - fraction) > .002f || size != goal || velocity != 0f || now - pressedAt < 240;
        if (visible && active && motion && busy && getLocalVisibleRect(viewport))
            postDelayed(frame, 24);
    }

    private final android.graphics.Path fill = new android.graphics.Path();
    private final android.graphics.Rect viewport = new android.graphics.Rect();

    private void progress(Canvas c,float time) {
        float sweep = shown*360;
        if (sweep > 0) {
            for (int i=5;i>=1;i--) {
                brush(null,ui.dark ? 0xFF00FFA5 : 0xFF00A876,ring * .105f,9+i*3);
                c.drawArc(-96,-96,96,96,-90,sweep,false,p);
            }
            brush(null,Color.WHITE,ring,10);
            c.drawArc(-96,-96,96,96,-90,sweep,false,p);
            brush(arc,Color.WHITE,ring,8);
            c.drawArc(-96,-96,96,96,-90,sweep,false,p);
            c.save();
            c.rotate(sweep);
            brush(null,Color.WHITE,ring,0);
            c.drawCircle(0,-96,4,p);
            c.restore();
        }
        for (int i=0;i<28;i++) {
            double a = time*Math.PI*(i%2==0 ? .5 : .75) + i*2.39996;
            float r = 104+i%5*1.9f;
            brush(null,ui.emerald(),ring*(.35f+i%6*.105f),0);
            c.drawCircle((float)Math.cos(a)*r,(float)Math.sin(a)*r,i%7==0 ? 1.45f : .7f,p);
        }
    }
}
