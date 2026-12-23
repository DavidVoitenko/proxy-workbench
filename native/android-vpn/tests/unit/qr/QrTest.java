// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.qr;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Map;
import java.util.Random;
import org.proxyworkbench.vpn.state.Json;

/** Codes of this phone and of the desktop, drawn flat, tilted, turned, blurred and badly lit. */
public final class QrTest {
    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    /** What a camera sees: the code turned by `angle`, tilted by `tilt`, soft by `blur` points, with a shadow and noise. */
    private static byte[] photo(boolean[][] code, int width, int height, double fill, double angle, double tilt, int blur, double noise,
                                double shadow, boolean inverted, Random random) {
        int size = code.length;
        double scale = Math.min(width, height) * fill / (size + 8), sin = Math.sin(angle), cos = Math.cos(angle);
        double[] picture = new double[width * height];
        for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) {
            double sum = 0;
            for (int part = 0; part < 4; part++) {
                double px = x + 0.25 + part % 2 * 0.5 - width / 2.0, py = y + 0.25 + part / 2 * 0.5 - height / 2.0;
                double depth = 1 + tilt * px / width + tilt * 0.6 * py / height;
                double u = (cos * px + sin * py) / depth / scale + size / 2.0, v = (-sin * px + cos * py) / depth / scale + size / 2.0;
                boolean paper = u >= -4 && v >= -4 && u < size + 4 && v < size + 4;
                boolean dark = u >= 0 && v >= 0 && u < size && v < size && code[(int) v][(int) u];
                sum += paper ? dark != inverted ? 30 : 225 : 120 + 30 * Math.sin(x / 9.0) * Math.cos(y / 13.0);
            }
            picture[y * width + x] = sum / 4 * (1 - shadow * x / width);
        }
        for (int turn = 0; turn < 2 && blur > 0; turn++) picture = soften(picture, width, height, blur, turn == 0);
        byte[] result = new byte[width * height];
        for (int i = 0; i < result.length; i++) result[i] = (byte) Math.max(0, Math.min(255, picture[i] + noise * random.nextGaussian()));
        return result;
    }

    private static double[] soften(double[] picture, int width, int height, int radius, boolean across) {
        double[] result = new double[picture.length];
        for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) {
            double sum = 0;
            int count = 0;
            for (int i = -radius; i <= radius; i++) {
                int px = across ? x + i : x, py = across ? y : y + i;
                if (px < 0 || py < 0 || px >= width || py >= height) continue;
                sum += picture[py * width + px];
                count++;
            }
            result[y * width + x] = sum / count;
        }
        return result;
    }

    private static String text(Random random, int length) {
        StringBuilder text = new StringBuilder();
        while (text.length() < length) text.append((char) (33 + random.nextInt(94)));
        return text.toString();
    }

    private static void modules() {
        Random random = new Random(1);
        for (int version = 1; version <= 40; version++) for (int level = 0; level < 4; level++) {
            String text = text(random, Qr.capacity(level, version) - 3);
            boolean[][] code = Qr.draw(text, level, random.nextInt(8));
            same((code.length - 17) / 4, version);
            same(Qr.text(code), text);
            // Damage up to the half of what the level can repair in the weakest block.
            int errors = Qr.checks(level, version) * Qr.blocks(level, version) / 20;
            boolean[][] used = Qr.reserved(version);
            for (int i = 0; i < errors; i++) {
                int x = random.nextInt(code.length), y = random.nextInt(code.length);
                if (!used[y][x]) code[y][x] ^= true;
            }
            same(Qr.text(code), text);
        }
        for (int checks : new int[]{10, 17, 30}) for (int round = 0; round < 200; round++) {
            int[] block = new int[checks + 1 + random.nextInt(100)], clean = block.clone(); // zeros are a valid block
            int errors = random.nextInt(checks / 2 + 1);
            for (int i = 0; i < errors; i++) block[random.nextInt(block.length)] = random.nextInt(256);
            expect(Qr.repair(block, checks) && Arrays.equals(block, clean));
        }
        int[] lost = new Random(3).ints(60, 0, 256).toArray();
        expect(!Qr.repair(lost, 10));
        expect(Qr.fits("a") && !Qr.fits(text(random, 2000)));
        boolean[][] mirrored = new boolean[21][21], code = Qr.draw("mirror");
        for (int y = 0; y < 21; y++) for (int x = 0; x < 21; x++) mirrored[x][y] = code[y][x];
        same(Qr.text(mirrored), "mirror");
        expect(Qr.text(new boolean[21][21]) == null && Qr.text(new boolean[22][22]) == null);
        System.out.println("QR modules OK");
    }

    private static void desktop() throws Exception {
        int count = 0;
        Map<String, Object> examples = Json.read(new String(Files.readAllBytes(Paths.get("tests/desktop/phone.json")), StandardCharsets.UTF_8));
        for (Object row : Json.list(examples, "qr")) {
            Map<String, Object> example = Json.object(row);
            java.util.List<String> lines = Json.strings(example, "rows");
            boolean[][] code = new boolean[lines.size()][lines.size()];
            for (int y = 0; y < code.length; y++) for (int x = 0; x < code.length; x++) code[y][x] = lines.get(y).charAt(x) == '1';
            same(Qr.text(code), Json.string(example, "text"));
            byte[] seen = photo(code, 720, 960, 0.9, 0.05, 0.1, 1, 4, 0.2, false, new Random(4));
            same(QrReader.read(seen, 720, 960, 720), Json.string(example, "text"));
            count++;
        }
        expect(count >= 4);
        System.out.println("QR codes of the desktop OK");
    }

    private static void photos() {
        Random random = new Random(11);
        String key = "vless://b831381d-6324-4d53-ad4f-8cda48b30811@203.0.113.7:443?security=reality&pbk=Z84J2IelR9ch3k8VtlVhhs5ycBUlXA7wHBWcBrjqnAw&sni=www.example.com";
        String part = QrSeries.split(new Random(2).ints(5000, 32, 127).collect(StringBuilder::new, (s, c) -> s.append((char) c), StringBuilder::append)
            .toString().getBytes(StandardCharsets.US_ASCII)).get(0);
        int right = 0, all = 0;
        long spent = 0;
        StringBuilder missed = new StringBuilder();
        int round = 0;
        for (String text : new String[]{"pwb-entry://task/abc", key, part}) {
            boolean[][] code = Qr.draw(text);
            for (double angle : new double[]{0, 0.12, 0.8, 1.57, -2.6}) for (double tilt : new double[]{0, 0.18, -0.3}) {
                int kind = (round++ * 7 + round / 3) % 3;
                int width = kind == 1 ? 960 : 720, height = kind == 1 ? 720 : 960;
                // The whole code is in the frame: a turned one needs more room, and a tilted one comes nearer on one side.
                double fill = (Math.abs(Math.sin(2 * angle)) > 0.3 ? 0.66 : 0.88) / (1 + 0.8 * Math.abs(tilt));
                byte[] seen = photo(code, width, height, fill, angle, tilt, kind == 2 ? 2 : 1, 3 + 5 * kind, 0.25 * kind, false, random);
                all++;
                long began = System.nanoTime();
                if (text.equals(QrReader.read(seen, width, height, width))) right++;
                else missed.append(code.length).append(' ').append(angle).append(' ').append(tilt).append(' ').append(kind).append('\n');
                spent += System.nanoTime() - began;
            }
        }
        // A camera gives many frames a second, so single misses do not matter. A wrong text would.
        System.out.println("QR photos read: " + right + " of " + all + ", ms for one: " + spent / 1_000_000 / all);
        if (right * 100 < all * 92) throw new AssertionError(missed);
        same(QrReader.read(photo(Qr.draw(key), 720, 720, 0.8, 0.1, 0, 1, 3, 0, true, random), 720, 720, 720), key); // light on dark
        // Rows of a camera are longer than the picture.
        byte[] tight = photo(Qr.draw(key), 640, 480, 0.95, 0, 0, 0, 2, 0, false, random), wide = new byte[700 * 480];
        for (int y = 0; y < 480; y++) System.arraycopy(tight, y * 640, wide, y * 700, 640);
        same(QrReader.read(wide, 640, 480, 700), key);
        for (int i = 0; i < 3; i++) {
            byte[] nothing = new byte[640 * 480];
            if (i == 1) random.nextBytes(nothing);
            if (i == 2) for (int j = 0; j < nothing.length; j++) nothing[j] = (byte) (j / 640 / 7 % 2 * 200);
            expect(QrReader.read(nothing, 640, 480, 640) == null);
        }
        expect(QrReader.read(new byte[10], 640, 480, 640) == null);
        System.out.println("QR photos OK");
    }

    private static String qrFrame(String ident, int number, int count, byte[] raw) {
        String encoded = java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(raw);
        String prefix = "PWQ1/" + ident + "/" + number + "/" + count + "/";
        java.util.zip.CRC32 crc = new java.util.zip.CRC32();
        crc.update((prefix + encoded).getBytes(StandardCharsets.US_ASCII));
        return prefix + String.format(java.util.Locale.ROOT, "%08x", crc.getValue()) + "/" + encoded;
    }

    private static void seriesBounds() {
        QrSeries tooMany = new QrSeries();
        same(tooMany.add(qrFrame("0123456789abcdef", 1, 201, new byte[]{'r', 'a'})), QrSeries.Seen.DAMAGED);

        QrSeries huge = new QrSeries();
        byte[] half = new byte[(QrSeries.MAX + 64) / 2 + 10];
        half[0] = 'r';
        same(huge.add(qrFrame("0123456789abcdef", 1, 2, half)), QrSeries.Seen.NEW);
        same(huge.add(qrFrame("0123456789abcdef", 2, 2, half)), QrSeries.Seen.DAMAGED);

        QrSeries badMode = new QrSeries();
        same(badMode.add(qrFrame("0123456789abcdef", 1, 1, new byte[]{'x', 'a'})), QrSeries.Seen.NEW);
        try {
            badMode.join();
            throw new AssertionError("invalid mode prefix accepted");
        } catch (org.proxyworkbench.vpn.servers.OpenNodes.Failure expected) {
            same(expected.code, "chunk_damaged");
        }
        System.out.println("QR series bounds OK");
    }

    public static void main(String[] args) throws Exception {
        modules();
        desktop();
        photos();
        seriesBounds();
    }
}
