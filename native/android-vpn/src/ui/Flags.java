// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.Shader;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.widget.LinearLayout;
import java.util.HashMap;
import java.util.Map;

/** Round, resolution-independent badges. What is not drawn here comes from the pictures of the phone, and an unknown code gets the globe. */
public final class Flags extends View {
    private static final int W=Color.WHITE, R=0xFFE51E39, B=0xFF0847AC, Y=0xFFFFD42A, G=0xFF069960,
        K=0xFF101216, C=0xFF249BE1, N=0xFF112E67, O=0xFFFF8522;
    private static final Map<String,int[]> BANDS = new HashMap<>();
    static {
        BANDS.put("NL",new int[]{0xFFB91834,W,0xFF1651A3});
        BANDS.put("DE",new int[]{Color.BLACK,0xFFDF0018,0xFFFFCE00});
        BANDS.put("PL",new int[]{W,0xFFDE123E});
        BANDS.put("RU",new int[]{W,0xFF0645A2,0xFFD62526});
        BANDS.put("UA",new int[]{0xFF005BBB,0xFFFFD500});
        BANDS.put("AT",new int[]{R,W,R});
        BANDS.put("EE",new int[]{0xFF1586D2,K,W});
        BANDS.put("LT",new int[]{0xFFFFBD28,0xFF007048,0xFFBE2438});
        BANDS.put("LV",new int[]{0xFFA01E38,0xFFA01E38,W,0xFFA01E38,0xFFA01E38});
        BANDS.put("BG",new int[]{W,G,R});
        BANDS.put("HU",new int[]{0xFFCF2340,W,0xFF44744F});
        BANDS.put("AM",new int[]{R,0xFF1539A9,0xFFFFA120});
        BANDS.put("ID",new int[]{R,W});
        BANDS.put("MC",new int[]{R,W});
        BANDS.put("LU",new int[]{R,W,C});
        BANDS.put("TH",new int[]{R,W,N,N,W,R});
        BANDS.put("YE",new int[]{R,W,K});
        BANDS.put("BO",new int[]{R,Y,G});
        BANDS.put("CO",new int[]{Y,Y,B,R});
        BANDS.put("PE",new int[]{R,W,R});
        BANDS.put("FR",new int[]{0xFF092E78,W,R});
        BANDS.put("IT",new int[]{G,W,R});
        BANDS.put("BE",new int[]{K,Y,R});
        BANDS.put("RO",new int[]{B,Y,R});
        BANDS.put("IE",new int[]{G,W,O});
        BANDS.put("NG",new int[]{G,W,G});
        BANDS.put("ML",new int[]{G,Y,R});
        BANDS.put("CI",new int[]{O,W,G});
        BANDS.put("GN",new int[]{R,Y,G});
        BANDS.put("TD",new int[]{N,Y,R});
    }
    private static final String VERTICAL = " PE FR IT BE RO IE NG ML CI GN TD ";
    private static final String SPECIAL = " FI SE DK NO IS CH US JP GB CA CN CZ BR TR IN ES PT GR GE IL AE SG VN KR AU NZ MX TW HK BD PK PH AR CL AZ KZ ZA MY ";
    private static Rect sample;     // where a flag lies in the pictures of this phone, at a text size of 100
    private static final Paint GLYPH_PAINT = new Paint();
    private static final java.util.concurrent.ConcurrentHashMap<String, Boolean> KNOWN = new java.util.concurrent.ConcurrentHashMap<>();
    private final String code, emoji;
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final Shader light = new RadialGradient(42,35,65,new int[]{0x1CFFFFFF,0x00FFFFFF,0x31000000},null,Shader.TileMode.CLAMP);

    private static boolean known(String code) {
        if (code == null || !code.matches("[A-Z]{2}")) return false;
        if (drawn(code)) return true;
        Boolean cached = KNOWN.get(code);
        if (cached != null) return cached;
        boolean ok;
        synchronized (GLYPH_PAINT) { ok = GLYPH_PAINT.hasGlyph(letters(code)); }
        if (KNOWN.size() > 256) KNOWN.clear();
        KNOWN.put(code, ok);
        return ok;
    }

    /** Without a place of its own, for a picture. Null where neither the app nor the fonts have one. */
    static View view(Ui ui,String code) { return known(code) ? new Flags(ui,code) : null; }

    public static void add(LinearLayout row,Ui ui,String code,int dp) {
        if (!known(code)) {
            ui.tile(row,"globe",dp,false);
            return;
        }
        int size = ui.dp(dp);
        row.addView(new Flags(ui,code),new LinearLayout.LayoutParams(size,size));
    }

    private static boolean drawn(String code) { return BANDS.containsKey(code) || SPECIAL.contains(" "+code+" "); }

    /** The two signs that the fonts of the phone join to a flag. */
    private static String letters(String code) {
        return new String(Character.toChars(0x1F1E6+code.charAt(0)-'A'))+new String(Character.toChars(0x1F1E6+code.charAt(1)-'A'));
    }

    private Flags(Ui ui,String code) {
        super(ui.activity);
        this.code=code;
        this.emoji=drawn(code) ? null : letters(code);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View v,Outline outline) { outline.setOval(0,0,v.getWidth(),v.getHeight()); }
        });
        setClipToOutline(true);
        setElevation(ui.dp(3));
    }

    @Override protected void onDraw(Canvas c) {
        c.scale(getWidth()/100f,getHeight()/100f);
        pen.setShader(null);
        pen.setStyle(Paint.Style.FILL);
        int[] bands=BANDS.get(code);
        if (bands!=null) {
            boolean vertical=VERTICAL.contains(" "+code+" ");
            for (int i=0;i<bands.length;i++) {
                float a=i*100f/bands.length,b=(i+1)*100f/bands.length;
                if (vertical) box(c,bands[i],a,0,b,100);
                else box(c,bands[i],0,a,100,b);
            }
        } else if (drawn(code)) emblem(c);
        else picture(c);
        pen.setShader(light);
        c.drawCircle(50,50,50,pen);
        pen.setShader(null);
        pen.setStyle(Paint.Style.STROKE);
        pen.setColor(0x48FFFFFF);
        pen.setStrokeWidth(1.6f);
        c.drawCircle(50,50,49.2f,pen);
    }

    /** The picture of a flag is wide and often waves, so its middle has to fill the circle. */
    private void picture(Canvas c) {
        String text=emoji != null ? emoji : letters(code);
        pen.setColor(K);
        pen.setTextSize(100);
        if (sample==null) sample=measure(text);
        float zoom=112f/Math.max(20,sample.height());
        c.save();
        c.translate(50,50);
        c.scale(zoom,zoom);
        c.drawText(text,-sample.exactCenterX(),-sample.exactCenterY(),pen);
        c.restore();
    }

    private Rect measure(String text) {
        Bitmap image=Bitmap.createBitmap(200,200,Bitmap.Config.ARGB_8888);
        new Canvas(image).drawText(text,20,140,pen);
        int left=200,right=0,top=200,bottom=0;
        for (int i=0;i<200;i++) if (Color.alpha(image.getPixel(i,100))>200) { left=Math.min(left,i); right=i; }
        int middle=(left+right)/2;
        for (int i=0;i<200;i++) if (Color.alpha(image.getPixel(middle,i))>200) { top=Math.min(top,i); bottom=i; }
        image.recycle();
        return new Rect(left-20,top-140,right-19,bottom-139);
    }

    private void box(Canvas c,int color,float l,float t,float r,float b) {
        pen.setColor(color); c.drawRect(l,t,r,b,pen);
    }
    private void disk(Canvas c,int color,float x,float y,float r) {
        pen.setColor(color); c.drawCircle(x,y,r,pen);
    }
    private void polygon(Canvas c,int color,float... xy) {
        path.rewind();
        path.moveTo(xy[0],xy[1]);
        for (int i=2;i<xy.length;i+=2) path.lineTo(xy[i],xy[i+1]);
        path.close(); pen.setColor(color); c.drawPath(path,pen);
    }
    private void star(Canvas c,int color,float x,float y,float radius) {
        path.rewind();
        for (int i=0;i<10;i++) {
            double a=i*Math.PI/5-Math.PI/2;
            float r=i%2==0 ? radius : radius*.4f;
            float u=x+r*(float)Math.cos(a),v=y+r*(float)Math.sin(a);
            if (i==0) path.moveTo(u,v); else path.lineTo(u,v);
        }
        path.close(); pen.setColor(color); c.drawPath(path,pen);
    }
    private void cross(Canvas c,int color,int x,int y,int r,int length) {
        box(c,color,x-r,y-length,x+r,y+length);
        box(c,color,x-length,y-r,x+length,y+r);
    }
    private void union(Canvas c) {
        c.drawColor(N);
        for (int i=0;i<2;i++) {
            c.save(); c.rotate(i==0 ? 33 : -33,50,50);
            box(c,W,-30,40,130,60);
            box(c,R,-30,46,130,54);
            c.restore();
        }
        cross(c,W,50,50,15,50); cross(c,R,50,50,9,50);
    }

    private void emblem(Canvas c) {
        switch(code) {
            case "FI": c.drawColor(W); cross(c,0xFF003783,38,50,11,63); break;
            case "SE": c.drawColor(0xFF006AA7); cross(c,Y,38,50,10,63); break;
            case "DK": c.drawColor(0xFFC60C30); cross(c,W,38,50,8,63); break;
            case "NO": case "IS":
                boolean no=code.equals("NO");
                c.drawColor(no ? R : B); cross(c,W,38,50,13,63); cross(c,no ? N : R,38,50,7,63); break;
            case "CH": c.drawColor(R); cross(c,W,50,50,9,29); break;
            case "JP": c.drawColor(W); disk(c,0xFFBC002D,50,50,27); break;
            case "BD": c.drawColor(0xFF006A4E); disk(c,R,44,50,28); break;
            case "GB": union(c); break;
            case "US": case "MY":
                boolean us=code.equals("US");
                c.drawColor(W);
                int n=us ? 13 : 14;
                for (int i=0;i<n;i+=2) box(c,R,0,i*100f/n,100,(i+1)*100f/n);
                box(c,N,0,0,51,700f/n);
                if (us) for (int j=0;j<6;j++) for (int i=0;i<5;i++) star(c,W,5+10*i+(j%2)*3,5+9*j,2.8f);
                else { disk(c,Y,25,28,17); disk(c,N,30,28,15); star(c,Y,37,28,10); }
                break;
            case "CA":
                c.drawColor(R); box(c,W,19,0,81,100);
                polygon(c,R,50,19,56,33,64,30,61,45,69,40,71,45,79,44,74,54,77,57,60,65,63,70,52,69,52,81,48,81,48,69,37,70,40,65,23,57,26,54,21,44,29,45,31,40,39,45,36,30,44,33);
                break;
            case "CN":
                c.drawColor(R); star(c,Y,25,31,15);
                star(c,Y,46,12,5); star(c,Y,55,23,5); star(c,Y,55,37,5); star(c,Y,46,48,5); break;
            case "CZ":
                c.drawColor(W); box(c,R,0,50,100,100); polygon(c,N,0,0,53,50,0,100); break;
            case "BR":
                c.drawColor(G); polygon(c,Y,0,50,50,16,100,50,50,84); disk(c,N,50,50,21);
                polygon(c,W,30,43,49,44,70,53,69,57,49,48,30,47); break;
            case "TR": case "PK":
                int base=code.equals("TR") ? R : 0xFF005531;
                c.drawColor(base); disk(c,W,41,50,26); disk(c,base,48,50,21); star(c,W,70,50,12);
                if (base!=R) box(c,W,0,0,16,100); break;
            case "IN":
                c.drawColor(W); box(c,O,0,0,100,33); box(c,G,0,67,100,100);
                disk(c,N,50,50,15); disk(c,W,50,50,12);
                for(int i=0;i<12;i++) { c.rotate(15,50,50); box(c,N,49.5f,37,50.5f,63); }
                break;
            case "ES":
                c.drawColor(R); box(c,Y,0,25,100,75); box(c,R,22,41,37,60);
                cross(c,W,29,51,1,7); box(c,O,20,36,39,40); break;
            case "PT":
                c.drawColor(R); box(c,0xFF006633,0,0,39,100); disk(c,Y,39,50,19);
                disk(c,R,39,50,13); disk(c,W,39,50,9); cross(c,B,39,50,2,6); break;
            case "GR":
                c.drawColor(W);
                for(int i=0;i<9;i+=2) box(c,B,0,i*100f/9,100,(i+1)*100f/9);
                box(c,B,0,0,55,55); cross(c,W,28,28,5,27); break;
            case "GE":
                c.drawColor(W); cross(c,R,50,50,9,50);
                for(int i=0;i<4;i++) cross(c,R,i%2==0 ? 24 : 76,i<2 ? 24 : 76,2,8); break;
            case "IL":
                c.drawColor(W); box(c,B,0,11,100,22); box(c,B,0,78,100,89);
                pen.setStyle(Paint.Style.STROKE); pen.setStrokeWidth(3);
                polygon(c,B,50,28,69,61,31,61); polygon(c,B,50,72,69,39,31,39); pen.setStyle(Paint.Style.FILL); break;
            case "AE": c.drawColor(W); box(c,G,0,0,100,33); box(c,K,0,67,100,100); box(c,R,0,0,26,100); break;
            case "SG":
                c.drawColor(W); box(c,R,0,0,100,50); disk(c,W,27,29,16); disk(c,R,33,29,15);
                for(int i=0;i<5;i++) star(c,W,36+9*(float)Math.cos(i*1.257),29+9*(float)Math.sin(i*1.257),3); break;
            case "VN": c.drawColor(R); star(c,Y,50,50,29); break;
            case "KR":
                c.drawColor(W); disk(c,R,50,50,24); pen.setColor(B); c.drawArc(26,26,74,74,0,180,true,pen);
                disk(c,R,38,50,12); disk(c,B,62,50,12);
                for(int i=0;i<4;i++) {
                    c.save(); c.rotate(45+90*i,50,50);
                    for(int j=0;j<3;j++) box(c,K,39,8+4*j,61,10+4*j);
                    c.restore();
                }
                break;
            case "AU": case "NZ":
                c.drawColor(N); c.save(); c.clipRect(0,0,50,50); c.scale(.5f,.5f); union(c); c.restore();
                int stars=code.equals("AU") ? W : R;
                star(c,stars,72,24,6); star(c,stars,58,49,6); star(c,stars,87,44,6); star(c,stars,71,74,6);
                if(stars==W) star(c,W,28,72,11); break;
            case "MX": c.drawColor(W); box(c,G,0,0,30,100); box(c,R,70,0,100,100); disk(c,0xFF976222,50,50,11); break;
            case "TW": c.drawColor(R); box(c,B,0,0,55,50); disk(c,W,29,28,12); break;
            case "HK":
                c.drawColor(R);
                for(int i=0;i<5;i++) {
                    pen.setColor(W); c.drawOval(45,24,57,48,pen); star(c,R,51,34,3);
                    c.rotate(72,50,50);
                }
                break;
            case "PH":
                c.drawColor(B); box(c,R,0,50,100,100); polygon(c,W,0,0,53,50,0,100); disk(c,Y,21,50,10); break;
            case "AR": c.drawColor(C); box(c,W,0,33,100,67); disk(c,Y,50,50,11); break;
            case "CL": c.drawColor(W); box(c,B,0,0,47,50); star(c,W,26,28,13); box(c,R,0,50,100,100); break;
            case "AZ": c.drawColor(R); box(c,C,0,0,100,33); box(c,G,0,67,100,100);
                disk(c,W,46,50,13); disk(c,R,50,50,11); star(c,W,62,50,6); break;
            case "KZ": c.drawColor(0xFF00AFCA); disk(c,Y,52,43,14); polygon(c,Y,22,57,52,65,82,57,52,74); break;
            case "ZA":
                c.drawColor(R); box(c,B,0,50,100,100);
                polygon(c,W,0,-3,54,34,100,34,100,66,54,66,0,103);
                polygon(c,G,0,4,53,40,100,40,100,60,53,60,0,96);
                polygon(c,Y,0,20,42,50,0,80); polygon(c,K,0,26,34,50,0,74); break;
        }
    }
}
