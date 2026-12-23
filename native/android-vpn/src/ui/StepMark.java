// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

public final class StepMark extends View {
    private final Ui ui;
    private final int phase;
    private boolean active;

    public void active(boolean value) {
        active = value;
        invalidate();
    }
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);

    public StepMark(Ui ui,int phase) {
        super(ui.activity);
        this.ui = ui;
        this.phase = phase;
        stroke.setStrokeCap(Paint.Cap.ROUND);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override protected void onDraw(Canvas c) {
        float r = getWidth()*.45f;
        c.translate(getWidth()*.5f,getHeight()*.5f);
        stroke.setStrokeWidth(ui.dp(2));
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setColor(phase>0 ? ui.muted() : ui.emerald());
        if (phase==0) {
            if (active && Ui.motion() && isShown() && getWindowVisibility()==VISIBLE) {
                c.rotate(SystemClock.uptimeMillis()%900*.4f);
                postInvalidateDelayed(34);
            }
            for (int i=0;i<9;i++) {
                stroke.setAlpha(255-i*24);
                c.drawLine(0,r*.64f,0,r,stroke);
                c.rotate(-40);
            }
        } else if (phase>0) c.drawCircle(0,0,r,stroke);
        else {
            stroke.setStyle(Paint.Style.FILL);
            c.drawCircle(0,0,r,stroke);
            stroke.setColor(ui.background());
            c.drawLine(-r*.45f,0,-r*.1f,r*.32f,stroke);
            c.drawLine(-r*.1f,r*.32f,r*.49f,-r*.35f,stroke);
        }
    }
}
