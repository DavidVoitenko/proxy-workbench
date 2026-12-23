// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.RelativeSizeSpan;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.session.Rate;

/** Rates are sampled by Model. A missing counter never becomes a row of pretend measurements. */
public final class Traffic extends View {
    private final Ui ui;
    private final TextView value;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final float[] from = new float[Rate.SIZE], to = new float[Rate.SIZE];
    private final ValueAnimator animator = ValueAnimator.ofFloat(0,1);
    private float mix = 1;
    private boolean ready;
    private Shader shade;

    public Traffic(Ui ui, LinearLayout pair, boolean upload, boolean vertical) {
        super(ui.activity);
        this.ui = ui;
        LinearLayout card = ui.column(pair);
        LinearLayout.LayoutParams slot = vertical ? Ui.wide(0) : Ui.share();
        if (upload) {
            if (vertical) slot.topMargin = ui.dp(10);
            else slot.setMarginStart(ui.dp(10));
        }
        card.setLayoutParams(slot);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setMinimumHeight(ui.dp(ui.compact() ? 112 : 130));
        Glass.apply(ui,card,Glass.CARD,24);
        int pad = ui.dp(ui.compact() ? 11 : 15);
        card.setPadding(pad,ui.dp(12),pad,ui.dp(10));
        TextView title = ui.type(card,Face.word(upload ? "upload" : "download"),ui.compact() ? 15 : 17,500);
        title.setCompoundDrawablesRelative(ui.icon(upload ? "up" : "down",20,ui.emerald()),null,null,null);
        title.setCompoundDrawablePadding(ui.dp(6));
        value = ui.type(card,"",ui.compact() ? 24 : 29,750);
        value.setFontFeatureSettings("tnum");
        value.setPadding(0,ui.dp(5),0,ui.dp(4));
        card.addView(this,new LinearLayout.LayoutParams(-1,ui.dp(ui.compact() ? 30 : 38)));
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        paint.setStrokeJoin(Paint.Join.ROUND);
        animator.setDuration(400);
        animator.setInterpolator(Ui.EASE);
        animator.addUpdateListener(a -> { mix=(Float)a.getAnimatedValue(); invalidate(); });
    }

    public void sample(String text, float[] values, float peak) {
        if (!text.contentEquals(value.getText())) {
            SpannableString span = new SpannableString(text);
            int end = 0;
            while (end<text.length() && !Character.isLetter(text.charAt(end))) end++;
            span.setSpan(new RelativeSizeSpan(.64f),end,text.length(),Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            value.setText(span);
        }
        animator.cancel();
        for (int i=0;i<values.length;i++) {
            from[i] += (to[i]-from[i])*mix;
            to[i] = values[i]/Math.max(1,peak);
        }
        if (ready && Ui.motion() && isShown()) animator.start();
        else { mix = 1; invalidate(); }
        ready = true;
    }

    public void stop() { animator.cancel(); }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        shade = new LinearGradient(0,0,0,h,ui.dark ? 0xAA00EE88 : 0x8800D688,0x0000CB90,Shader.TileMode.CLAMP);
    }

    @Override protected void onDraw(Canvas canvas) {
        float step = getWidth()/(float)(to.length-1), last = 0;
        path.rewind();
        for (int i=0;i<to.length;i++) {
            float y = getHeight()-ui.dp(2)-(from[i]+(to[i]-from[i])*mix)*(getHeight()-ui.dp(5));
            if (i==0) path.moveTo(0,y);
            else path.quadTo((i-1)*step,last,(i-.5f)*step,(last+y)*.5f);
            last=y;
        }
        path.lineTo(getWidth(),last);
        paint.setStyle(Paint.Style.STROKE);
        paint.setShader(null);
        paint.setColor(ui.emerald());
        paint.setStrokeWidth(ui.dp(3));
        canvas.drawPath(path,paint);
        path.lineTo(getWidth(),getHeight());
        path.lineTo(0,getHeight());
        path.close();
        paint.setShader(shade);
        paint.setStyle(Paint.Style.FILL);
        canvas.drawPath(path,paint);
    }
}
