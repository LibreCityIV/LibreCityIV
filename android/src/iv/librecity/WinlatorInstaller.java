package iv.librecity;

import android.app.PendingIntent;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import java.io.*;
import java.lang.ref.WeakReference;
import java.net.*;
import java.security.*;
import java.util.Arrays;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

/**
 * One pinned upstream APK. The WebView never supplies a URL, package, file or
 * checksum. The user's Android package installer always owns confirmation.
 */
public final class WinlatorInstaller {
    static final String PKG="com.winlator.vanilla";
    static final String SOURCE="https://github.com/StevenMXZ/Winlator-Ludashi/releases/download/v5-0-h/bionic-vanilla.apk";
    static final long BYTES=565908707L;
    static final String SHA256="801080557c6c7ed5be140801baab59591ed5226b688dc2083064b36e8cccc502";
    private static volatile String phase="";
    private static volatile int percent,sessionId=-1;
    private static volatile boolean stop,working;
    private static volatile WeakReference<MainActivity> current=new WeakReference<>(null);
    private static volatile Intent confirmation;
    private static volatile boolean foreground;
    private static volatile HttpsURLConnection active;
    private static File cache(Context ctx){return new File(ctx.getCacheDir(),SHA256+".apk");}
    private static boolean present(Context ctx){
        try{ctx.getPackageManager().getPackageInfo(PKG,0);return true;}
        catch(PackageManager.NameNotFoundException e){return false;}
    }
    static void resume(MainActivity ui){
        current=new WeakReference<>(ui);
        foreground=true;
        SharedPreferences state=ui.getSharedPreferences("winlator",Context.MODE_PRIVATE);
        long waiting=state.getLong("permissionAt",0);
        if(waiting!=0){
            state.edit().remove("permissionAt").apply();
            long elapsed=System.currentTimeMillis()-waiting;
            if(!working&&sessionId<0&&elapsed>=0&&elapsed<600000&&cache(ui).length()==BYTES)
                phase=ui.getPackageManager().canRequestPackageInstalls()?"permission":"denied";
        }
        if(!working&&sessionId<0&&present(ui)&&!phase.equals("installed")){
            phase="";cache(ui).delete();
        }
        advance(ui);
    }
    static void pause(MainActivity ui){if(current.get()==ui)foreground=false;}
    private static void notifyUI(){
        MainActivity ui=current.get();
        if(ui!=null)ui.runOnUiThread(()->{
            if(foreground&&current.get()==ui){
                advance(ui);
                ui.callback("installProgress",phase);
            }
        });
    }
    private static void advance(MainActivity ui){
        if(!foreground||working)return;
        if((phase.equals("permission")||phase.equals("denied"))&&ui.getPackageManager().canRequestPackageInstalls()){
            begin(ui);return;
        }
        if(confirmation!=null){
            Intent prompt=confirmation;
            confirmation=null;
            try{ui.startActivity(prompt);}
            catch(RuntimeException e){phase="blocked";}
        }else if(phase.equals("installed")){
            phase="";
            ui.getSharedPreferences("winlator",Context.MODE_PRIVATE).edit()
                .putBoolean("needFirst",false).putString("preferred",PKG).putBoolean("first-"+PKG,true).apply();
            try{
                ui.startActivity(new Intent().setClassName(PKG,"com.winlator.cmod.MainActivity")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            }catch(RuntimeException e){phase="open";}
        }
    }
    static JSONObject status()throws Exception{
        return new JSONObject().put("phase",phase).put("percent",percent);
    }
    static JSONObject action(MainActivity ui,String op)throws Exception{
        if("pause".equals(op)&&working&&"loading".equals(phase)){
            stop=true;
            HttpsURLConnection connection=active;
            if(connection!=null)new Thread(connection::disconnect).start();
        }else if("allow".equals(op)&&(phase.equals("permission")||phase.equals("denied"))&&!working){
            ui.runOnUiThread(()->{
                try{
                    ui.getSharedPreferences("winlator",Context.MODE_PRIVATE).edit()
                        .putLong("permissionAt",System.currentTimeMillis()).apply();
                    ui.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+ui.getPackageName())));
                }catch(RuntimeException e){phase="blocked";notifyUI();}
            });
        }else if("install".equals(op)&&!working&&sessionId<0)begin(ui);
        return status();
    }
    private static synchronized void begin(MainActivity ui){
        if(working||sessionId>=0||present(ui))return;
        if(!Arrays.asList(Build.SUPPORTED_ABIS).contains("arm64-v8a")){phase="unsupported";return;}
        Context ctx=ui.getApplicationContext();
        working=true;stop=false;phase="loading";percent=0;
        new Thread(()->{
            File apk=cache(ctx);
            try{
                if(apk.length()>BYTES)apk.delete();
                if(apk.getParentFile().getUsableSpace()<2*BYTES-apk.length()+67108864L){phase="space";return;}
                if(apk.length()!=BYTES)fetch(apk);
                if(stop){phase="paused";return;}
                phase="checking";
                if(!matches(apk)){apk.delete();phase="invalid";return;}
                PackageManager pm=ctx.getPackageManager();
                PackageInfo info=pm.getPackageArchiveInfo(apk.getPath(),0);
                if(info==null||!PKG.equals(info.packageName)){apk.delete();phase="invalid";return;}
                if(present(ctx)){phase="";return;}
                if(!pm.canRequestPackageInstalls()){phase="permission";return;}
                phase="staging";percent=0;
                submit(ctx,apk);
            }catch(Exception e){
                phase=stop?"paused":phase.equals("loading")?"network":"blocked";
            }finally{
                active=null;working=false;notifyUI();
            }
        },"Winlator installer").start();
    }
    private static void fetch(File apk)throws Exception{
        long offset=apk.length();
        URL url=new URL(SOURCE);
        for(int i=0;i<6;i++){
            String host=url.getHost();
            if(!url.getProtocol().equals("https")||!(host.equals("github.com")||host.endsWith(".githubusercontent.com")))throw new IOException();
            HttpsURLConnection conn=(HttpsURLConnection)url.openConnection();
            active=conn;
            try{
                conn.setConnectTimeout(20000);conn.setReadTimeout(35000);
                conn.setInstanceFollowRedirects(false);
                conn.setRequestProperty("Accept-Encoding","identity");
                if(offset>0)conn.setRequestProperty("Range","bytes="+offset+"-");
                int code=conn.getResponseCode();
                if(code>=300&&code<400){
                    String next=conn.getHeaderField("Location");
                    if(next==null)throw new IOException();
                    url=new URL(url,next);continue;
                }
                if(code==200)offset=0;
                else if(code!=206||!("bytes "+offset+"-"+(BYTES-1)+"/"+BYTES).equals(conn.getHeaderField("Content-Range")))throw new IOException();
                if(conn.getContentLengthLong()>=0&&conn.getContentLengthLong()!=BYTES-offset)throw new IOException();
                try(InputStream in=conn.getInputStream();FileOutputStream out=new FileOutputStream(apk,offset!=0)){
                    byte[] buf=new byte[262144];
                    int n;long total=offset;
                    while(!stop&&(n=in.read(buf))!=-1){
                        total+=n;
                        if(total>BYTES)throw new IOException();
                        out.write(buf,0,n);percent=(int)(total*100/BYTES);
                    }
                    if(total!=BYTES&&!stop)throw new IOException();
                }
                return;
            }finally{conn.disconnect();active=null;}
        }
        throw new IOException();
    }
    static boolean matches(File file)throws Exception{
        if(file.length()!=BYTES)return false;
        return SHA256.equals(MainActivity.hex(MainActivity.transfer(new FileInputStream(file),null)));
    }
    private static void submit(Context ctx,File file)throws Exception{
        PackageInstaller pi=ctx.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params=new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(PKG);
        params.setSize(BYTES);
        if(Build.VERSION.SDK_INT>=31)params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
        int id=pi.createSession(params);
        sessionId=id;
        boolean sent=false;
        try(PackageInstaller.Session session=pi.openSession(id)){
            MessageDigest sha=MessageDigest.getInstance("SHA-256");
            try(InputStream in=new FileInputStream(file);OutputStream out=session.openWrite("base.apk",0,BYTES)){
                byte[] buf=new byte[262144];
                int n;long total=0;
                while((n=in.read(buf))!=-1){
                    total+=n;
                    out.write(buf,0,n);sha.update(buf,0,n);
                    percent=(int)(total*100/BYTES);
                }
                if(total!=BYTES||!SHA256.equals(MainActivity.hex(sha.digest())))throw new IOException();
                session.fsync(out);
            }
            Intent result=new Intent(ctx,Result.class).setAction("iv.librecity.INSTALL."+id);
            int flags=PendingIntent.FLAG_UPDATE_CURRENT;
            if(Build.VERSION.SDK_INT>=31)flags|=PendingIntent.FLAG_MUTABLE;
            PendingIntent reply=PendingIntent.getBroadcast(ctx,id,result,flags);
            phase="confirm";
            session.commit(reply.getIntentSender());
            sent=true;
        }finally{
            if(!sent){sessionId=-1;pi.abandonSession(id);}
        }
    }
    public static final class Result extends BroadcastReceiver {
        @Override public void onReceive(Context ctx,Intent result){
            int id=result.getIntExtra(PackageInstaller.EXTRA_SESSION_ID,-1);
            if(id<0||id!=sessionId||!("iv.librecity.INSTALL."+id).equals(result.getAction()))return;
            int code=result.getIntExtra(PackageInstaller.EXTRA_STATUS,PackageInstaller.STATUS_FAILURE);
            if(code==PackageInstaller.STATUS_PENDING_USER_ACTION){
                confirmation=result.getParcelableExtra(Intent.EXTRA_INTENT);
                if(confirmation!=null){notifyUI();return;}
            }
            sessionId=-1;
            if(code==PackageInstaller.STATUS_SUCCESS){cache(ctx).delete();phase="installed";}
            else if(code==PackageInstaller.STATUS_FAILURE_ABORTED)phase="cancelled";
            else if(code==PackageInstaller.STATUS_FAILURE_STORAGE)phase="space";
            else if(code==PackageInstaller.STATUS_FAILURE_INCOMPATIBLE)phase="unsupported";
            else phase="blocked";
            notifyUI();
        }
    }
}
