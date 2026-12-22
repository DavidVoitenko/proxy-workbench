// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.List;

/**
 * Finds a QR code in one grey picture of a camera or a file. Pictures stay in memory and are
 * forgotten. A frame without a code is normal: the caller asks again with the next one.
 */
final class QrReader {
    private final int width, height;
    private final long[] sums;      // integral image, for thresholds that follow the light
    private final byte[] light;
    private final int stride;
    private boolean[] dark;

    /** One square with a square inside, a corner of a code. */
    private static final class Corner {
        double x, y, module;
        int hits = 1;
        Corner(double x, double y, double module) {
            this.x = x;
            this.y = y;
            this.module = module;
        }
    }

    private QrReader(byte[] light, int width, int height, int stride) {
        this.light = light;
        this.width = width;
        this.height = height;
        this.stride = stride;
        sums = new long[(width + 1) * (height + 1)];
        for (int y = 0; y < height; y++) {
            long row = 0;
            for (int x = 0; x < width; x++) {
                row += light[y * stride + x] & 255;
                sums[(y + 1) * (width + 1) + x + 1] = sums[y * (width + 1) + x + 1] + row;
            }
        }
    }

    /** The text of a code in the picture, or null. `light` holds one byte per point, rows are `stride` bytes apart. */
    static String read(byte[] light, int width, int height, int stride) {
        if (width < 21 || height < 21 || stride < width || light.length < (long) stride * (height - 1) + width) return null;
        QrReader reader = new QrReader(light, width, height, stride);
        // A window as large as a corner pattern follows shadows, a larger one keeps big modules whole.
        for (int part : new int[]{8, 3, 16}) for (boolean inverted : new boolean[]{false, true}) {
            reader.threshold(Math.max(width, height) / part, inverted);
            String text = reader.find();
            if (text != null) return text;
        }
        return null;
    }

    private void threshold(int window, boolean inverted) {
        dark = new boolean[width * height];
        int half = Math.max(4, window / 2);
        for (int y = 0; y < height; y++) {
            int top = Math.max(0, y - half), bottom = Math.min(height, y + half + 1);
            for (int x = 0; x < width; x++) {
                int left = Math.max(0, x - half), right = Math.min(width, x + half + 1);
                long sum = sums[bottom * (width + 1) + right] - sums[top * (width + 1) + right] - sums[bottom * (width + 1) + left]
                    + sums[top * (width + 1) + left], value = (long) (light[y * stride + x] & 255) * (right - left) * (bottom - top);
                // A flat surface is white, so its noise makes no patterns.
                dark[y * width + x] = inverted ? value * 100 > sum * 107 : value * 100 < sum * 93;
            }
        }
    }

    private boolean dark(double x, double y) {
        int column = (int) x, row = (int) y;
        return x >= 0 && y >= 0 && column < width && row < height && dark[row * width + column];
    }

    // ---- Corners ----

    private static boolean looksRight(int[] runs, double tolerance) {
        int total = 0;
        for (int run : runs) {
            if (run == 0) return false;
            total += run;
        }
        double module = total / 7.0, most = module * tolerance;
        return total >= 7 && Math.abs(runs[0] - module) < most && Math.abs(runs[1] - module) < most && Math.abs(runs[2] - 3 * module) < 3 * most
            && Math.abs(runs[3] - module) < most && Math.abs(runs[4] - module) < most;
    }

    /** Runs of a corner through a point along one direction: {middle offset, total length}, or null. */
    private double[] cross(double x, double y, double dx, double dy, double limit) {
        int[] runs = new int[5];
        int forward = 0, back = 0;
        while (dark(x + dx * forward, y + dy * forward) && forward <= limit) forward++;
        while (dark(x - dx * (back + 1), y - dy * (back + 1)) && back <= limit) back++;
        runs[2] = forward + back;
        int end = forward, start = back;
        for (int ring = 1; ring < 3; ring++) {
            boolean wanted = ring == 2;
            for (; end - forward <= limit && inside(x + dx * end, y + dy * end) && dark(x + dx * end, y + dy * end) == wanted; end++) runs[2 + ring]++;
            for (; start - back <= limit && inside(x - dx * (start + 1), y - dy * (start + 1)) && dark(x - dx * (start + 1), y - dy * (start + 1)) == wanted; start++)
                runs[2 - ring]++;
        }
        return looksRight(runs, 0.7) ? new double[]{(forward - back) / 2.0, runs[0] + runs[1] + runs[2] + runs[3] + runs[4]} : null;
    }

    private boolean inside(double x, double y) { return x >= 0 && y >= 0 && x < width && y < height; }

    private List<Corner> corners() {
        List<Corner> found = new ArrayList<>();
        int step = Math.max(1, height / 400);
        for (int y = step / 2; y < height; y += step) {
            int[] runs = new int[5];
            int from = 0;
            boolean color = false;
            for (int x = 0; x <= width; x++) {
                boolean now = x < width && dark[y * width + x];
                if (x < width && now == color) continue;
                System.arraycopy(runs, 1, runs, 0, 4);
                runs[4] = x - from;
                from = x;
                boolean ended = color;
                color = now;
                if (!ended || !looksRight(runs, 0.6)) continue;
                double middle = x - runs[4] - runs[3] - runs[2] / 2.0, limit = runs[2] * 3;
                double[] down = cross(middle, y, 0, 1, limit);
                if (down == null) continue;
                double[] across = cross(middle, y + down[0], 1, 0, limit);
                // A slanted line has the runs of a corner in two directions, but not in the third.
                if (across == null || cross(middle + across[0], y + down[0], 0.7071, 0.7071, limit * 1.5) == null) continue;
                merge(found, middle + across[0], y + down[0], (down[1] + across[1]) / 14);
            }
        }
        return found;
    }

    private static void merge(List<Corner> found, double x, double y, double module) {
        for (Corner corner : found) {
            if (Math.hypot(corner.x - x, corner.y - y) > 3 * corner.module || Math.abs(corner.module - module) > corner.module * 0.6) continue;
            corner.x = (corner.x * corner.hits + x) / (corner.hits + 1);
            corner.y = (corner.y * corner.hits + y) / (corner.hits + 1);
            corner.module = (corner.module * corner.hits + module) / (corner.hits + 1);
            corner.hits++;
            return;
        }
        found.add(new Corner(x, y, module));
    }

    // ---- The grid ----

    private String find() {
        List<Corner> corners = corners();
        corners.sort((a, b) -> b.hits - a.hits);
        if (corners.size() > 9) corners = corners.subList(0, 9);
        List<Object[]> triples = new ArrayList<>();
        for (int i = 0; i < corners.size(); i++) for (int j = i + 1; j < corners.size(); j++) for (int k = j + 1; k < corners.size(); k++) {
            Corner a = corners.get(i), b = corners.get(j), c = corners.get(k);
            double ab = Math.hypot(a.x - b.x, a.y - b.y), bc = Math.hypot(b.x - c.x, b.y - c.y), ca = Math.hypot(c.x - a.x, c.y - a.y);
            // The corner opposite the longest side is the one between the other two.
            Corner first = bc >= ab && bc >= ca ? a : ca >= ab ? b : c;
            Corner second = first == a ? b : a, third = first == c ? b : c;
            double one = Math.hypot(first.x - second.x, first.y - second.y), two = Math.hypot(first.x - third.x, first.y - third.y),
                longest = Math.max(ab, Math.max(bc, ca)), small = Math.min(a.module, Math.min(b.module, c.module)),
                large = Math.max(a.module, Math.max(b.module, c.module));
            double shape = Math.abs(one - two) / Math.max(one, two) + Math.abs(longest * longest / (one * one + two * two) - 1);
            if (small <= 0 || large > 2.2 * small || shape > 1 || Math.min(one, two) < 10 * small) continue;
            // Pictures have a downward axis, so a turn to the right is a positive product.
            boolean turned = (second.x - first.x) * (third.y - first.y) - (second.y - first.y) * (third.x - first.x) < 0;
            triples.add(new Object[]{shape + (large / small - 1) / 2, first, turned ? third : second, turned ? second : third});
        }
        triples.sort((a, b) -> Double.compare((Double) a[0], (Double) b[0]));
        for (int i = 0; i < Math.min(6, triples.size()); i++) {
            Object[] row = triples.get(i);
            String text = read((Corner) row[1], (Corner) row[2], (Corner) row[3]);
            if (text != null) return text;
        }
        return null;
    }

    /** The width of a module on the way between two corners. A turned code has wider runs along the rows. */
    private double module(Corner from, Corner to) {
        double length = Math.hypot(to.x - from.x, to.y - from.y), dx = (to.x - from.x) / length, dy = (to.y - from.y) / length;
        double[] one = cross(from.x, from.y, dx, dy, from.module * 9), two = cross(to.x, to.y, dx, dy, to.module * 9);
        return one != null && two != null ? (one[1] + two[1]) / 14 : one != null ? one[1] / 7 : two != null ? two[1] / 7 : (from.module + to.module) / 2;
    }

    private String read(Corner corner, Corner right, Corner below) {
        double across = Math.hypot(right.x - corner.x, right.y - corner.y) / module(corner, right),
            down = Math.hypot(below.x - corner.x, below.y - corner.y) / module(corner, below);
        int guess = (int) Math.round(((across + down) / 2 + 7 - 17) / 4);
        for (int change : new int[]{0, 1, -1, 2, -2}) {
            int version = guess + change;
            if (version < 1 || version > 40) continue;
            int size = version * 4 + 17;
            double far = size - 3.5, fourthX = right.x + below.x - corner.x, fourthY = right.y + below.y - corner.y, place = far;
            double[][] marks = {null, {fourthX, fourthY, far}};
            if (version > 1) {
                // The mark near the fourth corner shows how the paper or the phone is tilted.
                double share = 1 - 3.0 / (size - 7), x = corner.x + share * (fourthX - corner.x), y = corner.y + share * (fourthY - corner.y);
                double[] mark = mark(x, y, (corner.module + right.module + below.module) / 3, corner, right, below);
                if (mark != null) marks[0] = new double[]{mark[0], mark[1], size - 6.5};
            }
            for (double[] mark : marks) {
                if (mark == null) continue;
                double[] map = perspective(new double[][]{{3.5, 3.5}, {far, 3.5}, {3.5, far}, {mark[2], mark[2]}},
                    new double[][]{{corner.x, corner.y}, {right.x, right.y}, {below.x, below.y}, {mark[0], mark[1]}});
                if (map == null) continue;
                String text = timed(map, size) ? Qr.text(sample(map, size)) : null;
                if (text != null) return text;
            }
        }
        return null;
    }

    /** The small square nearest to the expected place. */
    private double[] mark(double x, double y, double module, Corner corner, Corner right, Corner below) {
        double span = Math.hypot(right.x - corner.x, right.y - corner.y), ax = (right.x - corner.x) / span, ay = (right.y - corner.y) / span;
        double tall = Math.hypot(below.x - corner.x, below.y - corner.y), bx = (below.x - corner.x) / tall, by = (below.y - corner.y) / tall;
        double[] best = null;
        double lowest = 3.6; // of 25 modules
        double step = Math.max(1, module / 3), reach = Math.max(6 * module, Math.min(span, tall) * 0.16);
        for (double dy = -reach; dy <= reach; dy += step) for (double dx = -reach; dx <= reach; dx += step) {
            if (!dark(x + dx, y + dy)) continue;
            double misses = 0;
            for (int row = -2; row <= 2 && misses < lowest; row++) for (int column = -2; column <= 2; column++) {
                boolean wanted = Math.max(Math.abs(row), Math.abs(column)) != 1;
                if (dark(x + dx + module * (column * ax + row * bx), y + dy + module * (column * ay + row * by)) != wanted) misses++;
            }
            misses += Math.hypot(dx, dy) / reach * 0.5;
            if (misses < lowest) {
                lowest = misses;
                best = new double[]{x + dx, y + dy};
            }
        }
        if (best == null) return null;
        for (int i = 0; i < 2; i++) { // to the middle of the dark square
            double[] middle = {0, 0};
            for (int axis = 0; axis < 2; axis++) {
                double dx = axis == 0 ? ax : bx, dy = axis == 0 ? ay : by;
                int forward = 0, back = 0;
                while (dark(best[0] + dx * (forward + 1), best[1] + dy * (forward + 1)) && forward < 2 * module) forward++;
                while (dark(best[0] - dx * (back + 1), best[1] - dy * (back + 1)) && back < 2 * module) back++;
                middle[0] += dx * (forward - back) / 2;
                middle[1] += dy * (forward - back) / 2;
            }
            best[0] += middle[0];
            best[1] += middle[1];
        }
        return best;
    }

    /** Eight numbers that take a place in the grid to a place in the picture. */
    private static double[] perspective(double[][] from, double[][] to) {
        double[][] rows = new double[8][9];
        for (int i = 0; i < 4; i++) {
            double x = from[i][0], y = from[i][1];
            for (int axis = 0; axis < 2; axis++) {
                double[] row = rows[2 * i + axis];
                row[3 * axis] = x;
                row[3 * axis + 1] = y;
                row[3 * axis + 2] = 1;
                row[6] = -x * to[i][axis];
                row[7] = -y * to[i][axis];
                row[8] = to[i][axis];
            }
        }
        for (int column = 0; column < 8; column++) {
            int best = column;
            for (int row = column; row < 8; row++) if (Math.abs(rows[row][column]) > Math.abs(rows[best][column])) best = row;
            double[] pivot = rows[best];
            rows[best] = rows[column];
            rows[column] = pivot;
            if (Math.abs(pivot[column]) < 1e-9) return null;
            for (int row = 0; row < 8; row++) {
                if (row == column) continue;
                double factor = rows[row][column] / pivot[column];
                if (factor != 0) for (int i = column; i < 9; i++) rows[row][i] -= factor * pivot[i];
            }
        }
        double[] result = new double[8];
        for (int i = 0; i < 8; i++) result[i] = rows[i][8] / rows[i][i];
        return result;
    }

    private boolean at(double[] map, double x, double y) {
        double scale = map[6] * x + map[7] * y + 1;
        return dark((map[0] * x + map[1] * y + map[2]) / scale, (map[3] * x + map[4] * y + map[5]) / scale);
    }

    /** The dotted lines between the corners tell a right size from a wrong one before the costly part. */
    private boolean timed(double[] map, int size) {
        int right = 0, all = 0;
        for (int i = 8; i < size - 8; i++, all += 2) {
            if (at(map, i + 0.5, 6.5) == (i % 2 == 0)) right++;
            if (at(map, 6.5, i + 0.5) == (i % 2 == 0)) right++;
        }
        return right * 10 >= all * 8;
    }

    private boolean[][] sample(double[] map, int size) {
        boolean[][] code = new boolean[size][size];
        for (int y = 0; y < size; y++) for (int x = 0; x < size; x++) {
            int votes = at(map, x + 0.5, y + 0.5) ? 2 : 0; // the middle counts twice
            for (int i = 0; i < 4; i++) if (at(map, x + 0.5 + (i % 2 == 0 ? -0.2 : 0.2), y + 0.5 + (i < 2 ? -0.2 : 0.2))) votes++;
            code[y][x] = votes >= 3;
        }
        return code;
    }
}
