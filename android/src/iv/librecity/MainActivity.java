package iv.librecity;

import android.app.Activity;
import android.content.*;
import android.net.Uri;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.webkit.*;
import android.view.WindowManager;
import android.widget.Toast;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    static { System.loadLibrary("prepare"); }
    static native String prepare(String args, String folder, String hash);
    private static native String progress();
    private WebView ui;
    private volatile Uri root, destination;
    private final Map<String,Uri> archives=new java.util.concurrent.ConcurrentHashMap<>();
    private volatile String choosing;

    private volatile JSONObject review;
    volatile String resultPath="", backup="";
    volatile boolean custom, basic;
    volatile String version="";
    private volatile String folder="", stage="", error="", size="";
    private volatile int percent;
    private volatile boolean running, ru, copy;
    private ContentResolver resolver;
    String t(String en,String russian) { return ru ? russian : en; }

    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        resolver=getContentResolver();
        ui=new WebView(this);
        android.widget.FrameLayout layout=new android.widget.FrameLayout(this);
        layout.setBackgroundColor(0xff162432);
        layout.addView(ui);
        layout.setOnApplyWindowInsetsListener((view,insets)->{
            view.setPadding(insets.getSystemWindowInsetLeft(),insets.getSystemWindowInsetTop(),
                insets.getSystemWindowInsetRight(),insets.getSystemWindowInsetBottom());
            return insets;
        });
        WebSettings settings=ui.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBlockNetworkLoads(true);
        settings.setJavaScriptEnabled(true);
        ui.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest req){
                Uri u=req.getUrl();
                if(req.isForMainFrame() && req.hasGesture() && u.toString().matches("https://www[.]nexusmods[.]com/gta4/mods/[0-9]+[?]tab=files")){
                    try { startActivity(new Intent(Intent.ACTION_VIEW,u)); }
                    catch(ActivityNotFoundException e){Toast.makeText(MainActivity.this,u.toString(),Toast.LENGTH_LONG).show();}
                }
                return true;
            }
        });
        ui.addJavascriptInterface(new Actions(),"Android");
        setContentView(layout);
        try (InputStream stream=getAssets().open("index.html")) {
            ui.loadDataWithBaseURL("https://local.invalid/",new String(read(stream,1024*1024),"UTF-8"),
                                   "text/html","UTF-8",null);
        } catch(Exception e) { throw new IllegalStateException(e); }
    }

    private class Actions {
        @JavascriptInterface public String call(String action,String json) throws Exception {
            if (action.equals("reset") && !running && !stage.equals("done")) {
                review=null;stage="";error="";
            } else if (action.equals("archive") && !running && !stage.equals("done")) {
                String field=new JSONObject(json).getString("field");
                if(!field.matches("mod-[a-z0-9-]+"))throw new IOException("Unknown mod");
                choosing=field.substring(4);
                runOnUiThread(()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION),44));
            } else if (action.equals("choose") && !running && !stage.equals("done")) {
                int code=new JSONObject(json).optString("field").equals("destination")?43:42;
                runOnUiThread(()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION),code));
            } else if (action.equals("start") && !running && root!=null && !stage.equals("done")) {
                JSONObject options=new JSONObject(json);
                ru=options.getBoolean("ru");
                size=options.getString("size");
                copy=options.getBoolean("copy");
                if(copy && destination==null)return new JSONObject().put("error",t("Choose a destination","Выберите папку для копии")).toString();
                review=null;backup="";custom=false;
                running=true; stage="check"; percent=0; error="";
                runOnUiThread(()->getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
                new Thread(()->{
                    File work=new File(getCacheDir(),"setup-"+UUID.randomUUID());
                    try {
                        if(!work.mkdir())throw new IOException("Storage unavailable");
                        copyArchives(options.optJSONObject("addons"),work);
                        review=new GameTree(MainActivity.this,root,copy).run(json,destination,work);
                        stage=review==null ? "done" : "review";
                    }
                    catch(Exception e) { error=e.getMessage()==null ? e.toString() : e.getMessage(); stage=""; }
                    finally {
                        clean(work);
                        running=false;
                        runOnUiThread(()->getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
                    }
                }).start();
            } else if (action.equals("remove") && stage.equals("done") && !running) {
                runOnUiThread(()->{
                    Uri me=Uri.parse("package:"+getPackageName());
                    try { startActivity(new Intent(Intent.ACTION_DELETE,me)); }
                    catch(ActivityNotFoundException e) {
                        startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS,me));
                    }
                });
            } else if(action.equals("quit") && !running) {runOnUiThread(()->finish());}
            String text=progress();
            JSONObject response=new JSONObject().put("path",resultPath).put("backup",backup).put("review",review).put("custom",custom).put("basic",basic).put("version",version).put("error",error)
                .put("stage",stage).put("percent",percent).put("size",size).put("copy",copy);
            if(running && !text.isEmpty())response.put("stage",text.split(":")[0]).put("percent",Integer.parseInt(text.split(":")[1]));
            return response.toString();
        }
    }

    // A user-selected content URI grants read access only to that document.
    private void copyArchives(JSONObject selected,File work)throws Exception{
        if(selected==null)return;
        long remaining=2147483648L;
        byte[] buffer=new byte[131072];
        for(Iterator<String> it=selected.keys();it.hasNext();){
            String key=it.next();
            Uri uri=archives.get(key);
            if(uri==null||!key.matches("[a-z0-9-]+"))throw new IOException(t("Select the archive again.","Выберите архив ещё раз."));
            step("imports",0);
            try(InputStream src=resolver.openInputStream(uri);
                OutputStream dst=new FileOutputStream(new File(work,"nexus-"+key))){
                if(src==null)throw new IOException(t("Cannot open archive","Не удалось прочитать архив"));
                int n;
                while((n=src.read(buffer))!=-1){
                    remaining-=n;
                    if(remaining<0)throw new IOException("Nexus · 2 GiB");
                    dst.write(buffer,0,n);
                }
            }
        }
    }

    @Override public void onBackPressed(){
        if(running) Toast.makeText(this,t("Wait for verification","Дождитесь проверки"),Toast.LENGTH_SHORT).show();
        else super.onBackPressed();
    }
    @Override protected void onActivityResult(int request,int result,Intent data) {
        super.onActivityResult(request,result,data);
        if(request==44){
            String key=choosing;choosing=null;
            if(key==null||result!=RESULT_OK||data==null||running)return;
            Uri file=data.getData();
            if(file==null||!"content".equals(file.getScheme()))return;
            String name=key;
            String display=android.provider.OpenableColumns.DISPLAY_NAME;
            try(android.database.Cursor row=resolver.query(file,new String[]{display},null,null,null)){
                if(row!=null && row.moveToFirst() && !row.isNull(0))name=row.getString(0);
            }catch(RuntimeException ignored){}
            archives.put(key,file);
            error="";review=null;stage="";
            ui.evaluateJavascript("window.chosen("+JSONObject.quote("mod-"+key)+","+JSONObject.quote(name)+")",null);
            return;
        }
        if((request!=42&&request!=43)||result!=RESULT_OK||data==null||running)return;
        Uri tree=data.getData();
        if(tree==null || !"com.android.externalstorage.documents".equals(tree.getAuthority())){
            Toast.makeText(this,"Choose phone storage · Выберите память телефона",Toast.LENGTH_LONG).show();
            return;
        }
        String id=DocumentsContract.getTreeDocumentId(tree);
        Uri selected=DocumentsContract.buildDocumentUriUsingTree(tree,id);
        String field=request==42?"game":"destination";
        if(request==42)root=selected;else destination=selected;
        folder=id.substring(id.indexOf(':')+1);
        error="";review=null;stage="";
        ui.evaluateJavascript("window.chosen("+JSONObject.quote(field)+","+JSONObject.quote(folder)+")",null);
    }

    void step(String action,int value){stage=action;percent=value;}

    static byte[] read(InputStream stream,int max)throws IOException{
        ByteArrayOutputStream data=new ByteArrayOutputStream();
        byte[] buf=new byte[8192];int n;
        while((n=stream.read(buf))!=-1){
            if(data.size()+n>max)throw new IOException("File too large");
            data.write(buf,0,n);
        }
        return data.toByteArray();
    }
    static byte[] transfer(InputStream in,OutputStream out)throws Exception{
        MessageDigest sha=MessageDigest.getInstance("SHA-256");
        try(InputStream src=in;OutputStream dst=out){
            if(src==null)throw new IOException("Cannot read");
            byte[] buf=new byte[131072];int n;
            while((n=src.read(buf))!=-1){sha.update(buf,0,n);if(dst!=null)dst.write(buf,0,n);}
        }
        return sha.digest();
    }
    static String hex(byte[] hash){
        StringBuilder text=new StringBuilder();
        for(byte b:hash)text.append(String.format(Locale.ROOT,"%02x",b&255));
        return text.toString();
    }
    private static void clean(File f){
        File[] list=f.listFiles();if(list!=null)for(File item:list)clean(item);
        f.delete();
    }
}
