// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.probes;
import android.app.Activity;
import android.app.Instrumentation;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

public final class Probe extends Instrumentation {
    public static final class Launcher extends Activity {}
    private String tag;
    private static final String V4="93.184.216.36", V6="2001:db8:24::36";
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        tag=args.getString("tag");
        if(!"redroid13_arm64_only".equals(android.os.Build.MODEL)) tag=null;
        start();
    }
    private String query(String ip,boolean tcp) throws Exception {
        byte[] bytes=tag.getBytes(StandardCharsets.US_ASCII);
        if(tcp) {
            try(Socket s=new Socket()){
                s.connect(new InetSocketAddress(ip,18080),2500);
                s.setSoTimeout(2600);
                s.getOutputStream().write((tag+"\n").getBytes(StandardCharsets.US_ASCII));
                String line=new BufferedReader(new InputStreamReader(s.getInputStream(),StandardCharsets.US_ASCII)).readLine();
                return checkReply(line);
            }
        }
        try(DatagramSocket ds=new DatagramSocket()){
            ds.connect(new InetSocketAddress(ip,18081));
            ds.setSoTimeout(2800);
            ds.send(new DatagramPacket(bytes,bytes.length));
            DatagramPacket pkt=new DatagramPacket(new byte[128],128);
            ds.receive(pkt);
            return checkReply(new String(pkt.getData(),0,pkt.getLength(),StandardCharsets.US_ASCII));
        }
    }
    private String checkReply(String line) {
        if(line==null||!line.startsWith(tag+" ")) return "bad";
        String source=line.substring(tag.length()+1);
        if(source.equals("93.184.216.41")||source.equals("2001:db8:24::41"))return "A";
        if(source.equals("93.184.216.42")||source.equals("2001:db8:24::42"))return "B";
        if(source.equals("93.184.216.33")||source.startsWith("2001:db8:23:"))return "direct";
        return "unexpected";
    }
    private String resolve() throws Exception {
        for(InetAddress item:InetAddress.getAllByName(tag+".lab241.test"))
            if(V4.equals(item.getHostAddress()))return "ok";
        return "missing";
    }
    private static String run(Callable<String> op) {
        try { return op.call(); }
        catch(UnknownHostException | SocketTimeoutException | NoRouteToHostException e) {return "blocked";}
        catch(SocketException e){return "socket";}
        catch(Exception e){return "error-"+e.getClass().getSimpleName();}
    }
    @Override public void onStart() {
        Bundle result=new Bundle();
        if(tag==null||!tag.matches("[a-z0-9-]{3,48}")) {finish(Activity.RESULT_CANCELED,result);return;}
        result.putString("tag",tag);
        result.putString("uid",String.valueOf(android.os.Process.myUid()));
        ConnectivityManager cm=getTargetContext().getSystemService(ConnectivityManager.class);
        Network network=cm.getActiveNetwork();
        NetworkCapabilities cap=cm.getNetworkCapabilities(network);
        result.putString("transport",cap==null?"none":cap.hasTransport(NetworkCapabilities.TRANSPORT_VPN)?"vpn":cap.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)?"eth":"other");
        ExecutorService workers=Executors.newFixedThreadPool(5);
        LinkedHashMap<String,Future<String>> jobs=new LinkedHashMap<>();
        jobs.put("tcp4",workers.submit(()->run(()->query(V4,true))));
        jobs.put("udp4",workers.submit(()->run(()->query(V4,false))));
        jobs.put("tcp6",workers.submit(()->run(()->query(V6,true))));
        jobs.put("udp6",workers.submit(()->run(()->query(V6,false))));
        jobs.put("dns",workers.submit(()->run(this::resolve)));
        for(String k:jobs.keySet()) {
            try {result.putString(k,jobs.get(k).get(7000,TimeUnit.MILLISECONDS));}
            catch(Exception e){result.putString(k,"timeout");}
        }
        workers.shutdownNow();
        finish(Activity.RESULT_OK,result);
    }
}
