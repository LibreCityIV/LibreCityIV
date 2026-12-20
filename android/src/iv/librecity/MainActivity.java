package iv.librecity;

import android.app.Activity;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.webkit.*;
import android.view.WindowManager;
import android.widget.Toast;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    static { System.loadLibrary("prepare"); }
    private static native String prepare(String args, String folder, String hash);
    private static native String progress();
    private WebView ui;
    private volatile Uri root;
    private volatile String folder="", stage="", error="", size="";
    private volatile int percent;
    private volatile boolean running, ru, fusion;
    private ContentResolver resolver;
    private String t(String en,String russian) { return ru ? russian : en; }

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
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest req){ return true; }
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
            if (action.equals("choose") && !running && !stage.equals("done")) {
                runOnUiThread(()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION),42));
            } else if (action.equals("start") && !running && root!=null && !stage.equals("done")) {
                JSONObject options=new JSONObject(json);
                ru=options.getBoolean("ru");
                size=options.getString("size");
                fusion=options.getBoolean("fusion");
                running=true; stage="check"; percent=0; error="";
                runOnUiThread(()->getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
                new Thread(()->{
                    try { install(json); stage="done"; }
                    catch(Exception e) { error=e.getMessage()==null ? e.toString() : e.getMessage(); stage=""; }
                    finally {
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
            JSONObject response=new JSONObject().put("path",folder).put("error",error)
                .put("stage",stage).put("percent",percent).put("size",size).put("fusion",fusion);
            if(running && !text.isEmpty())response.put("stage",text.split(":")[0]).put("percent",Integer.parseInt(text.split(":")[1]));
            return response.toString();
        }
    }

    @Override public void onBackPressed(){
        if(running) Toast.makeText(this,t("Wait for verification","Дождитесь проверки"),Toast.LENGTH_SHORT).show();
        else super.onBackPressed();
    }
    @Override protected void onActivityResult(int request,int result,Intent data) {
        if(request!=42||result!=RESULT_OK||data==null||running)return;
        Uri tree=data.getData();
        if(tree==null || !"com.android.externalstorage.documents".equals(tree.getAuthority())){
            Toast.makeText(this,"Choose phone storage · Выберите память телефона",Toast.LENGTH_LONG).show();
            return;
        }
        String id=DocumentsContract.getTreeDocumentId(tree);
        root=DocumentsContract.buildDocumentUriUsingTree(tree,id);
        folder=id.substring(id.indexOf(':')+1);
        error="";
        ui.evaluateJavascript("window.chosen("+JSONObject.quote(folder)+")",null);
    }

    private Map<String,Uri> children(Uri dir)throws IOException{
        if(dir==null)throw new IOException(t("Missing game folder","Отсутствует папка игры"));
        Uri query=DocumentsContract.buildChildDocumentsUriUsingTree(dir,DocumentsContract.getDocumentId(dir));
        Map<String,Uri> files=new HashMap<>();
        try(Cursor c=resolver.query(query,new String[]{Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME},null,null,null)){
            if(c==null)throw new IOException("Storage unavailable");
            while(c.moveToNext()){
                String key=c.getString(1).toLowerCase(Locale.ROOT);
                Uri item=DocumentsContract.buildDocumentUriUsingTree(dir,c.getString(0));
                if(files.put(key,item)!=null)throw new IOException("Duplicate · "+key);
            }
        }
        return files;
    }
    private Uri require(Map<String,Uri> list,String name)throws IOException{
        if(!list.containsKey(name))throw new IOException(t("Incomplete installation. Missing ","Неполная установка. Отсутствует ")+name);
        return list.get(name);
    }
    private static byte[] read(InputStream stream,int max)throws IOException{
        ByteArrayOutputStream data=new ByteArrayOutputStream();
        byte[] buf=new byte[8192];int n;
        while((n=stream.read(buf))!=-1){
            if(data.size()+n>max)throw new IOException("File too large");
            data.write(buf,0,n);
        }
        return data.toByteArray();
    }
    private byte[] original(Uri doc)throws IOException{
        if(doc==null)return new byte[0];
        try(InputStream in=resolver.openInputStream(doc)){return read(in,65536);}
    }
    private static byte[] transfer(InputStream in,OutputStream out)throws Exception{
        MessageDigest sha=MessageDigest.getInstance("SHA-256");
        try(InputStream src=in;OutputStream dst=out){
            if(src==null)throw new IOException("Cannot read");
            byte[] buf=new byte[131072];int n;
            while((n=src.read(buf))!=-1){sha.update(buf,0,n);if(dst!=null)dst.write(buf,0,n);}
        }
        return sha.digest();
    }
    private static String hex(byte[] hash){
        StringBuilder text=new StringBuilder();
        for(byte b:hash)text.append(String.format(Locale.ROOT,"%02x",b&255));
        return text.toString();
    }
    private void copy(File src,Uri doc)throws Exception{
        if(src.isDirectory()){
            for(File f:Objects.requireNonNull(src.listFiles()))copy(f,create(doc,f,f.getName()));
        }else{
            byte[] hash=transfer(new FileInputStream(src),Objects.requireNonNull(resolver.openOutputStream(doc,"w")));
            if(!Arrays.equals(hash,transfer(resolver.openInputStream(doc),null)))throw new IOException("SHA-256 · "+src.getName());
        }
    }
    private Uri create(Uri parent,File f,String name)throws Exception{
        Uri doc=DocumentsContract.createDocument(resolver,parent,f.isDirectory()?Document.MIME_TYPE_DIR:"application/octet-stream",name);
        if(doc==null)throw new IOException("Cannot create · "+name);
        if(!DocumentsContract.getDocumentId(doc).endsWith("/"+name)){
            DocumentsContract.deleteDocument(resolver,doc);
            throw new IOException("Conflict · "+name);
        }
        return doc;
    }
    private Uri rename(Uri doc,String name)throws Exception{
        Uri moved=DocumentsContract.renameDocument(resolver,doc,name);
        if(moved==null)throw new IOException("Rename · "+name);
        return moved;
    }
    private static void clean(File f){
        File[] list=f.listFiles();if(list!=null)for(File item:list)clean(item);
        f.delete();
    }
    private void install(String json)throws Exception{
        Map<String,Uri> files=children(root);
        Uri exe=require(files,"gtaiv.exe");
        require(children(require(children(require(files,"common")),"data")),"gta.dat");
        Map<String,Uri> pc=children(require(files,"pc"));
        require(pc,"audio");
        require(children(require(children(require(pc,"models")),"cdimages")),"vehicles.img");
        if(fusion)for(String mod:new String[]{"plugins","update","scripts","mods","cleo","dsound.dll","dinput8.dll","d3d9.dll","vulkan.dll","xlive.dll","version.dll","dxgi.dll","winmm.dll"})
            if(files.containsKey(mod))throw new IOException(mod+" · "+t("Turn off FusionFix to keep existing mods.","Отключите FusionFix, чтобы сохранить установленные моды."));
        String backupName="commandline.before-libre.txt";
        Uri old=files.get("commandline.txt");
        if(old!=null && files.containsKey(backupName))backupName="commandline.before-libre-"+System.currentTimeMillis()+".txt";
        byte[] bytes=original(old);
        String hash=fusion?hex(transfer(resolver.openInputStream(exe),null)):"";
        File work=new File(getCacheDir(),"setup-"+UUID.randomUUID());
        File output=new File(work,"output");
        if(!output.mkdirs())throw new IOException("Storage unavailable");
        Map<String,Uri> created=new LinkedHashMap<>();
        Uri backup=null;
        try{
            try(FileOutputStream file=new FileOutputStream(new File(work,"original"))){file.write(bytes);}
            String problem=prepare(json,work.getAbsolutePath(),hash);
            if(!problem.isEmpty())throw new IOException(problem);
            stage="write";
            File[] list=Objects.requireNonNull(output.listFiles());
            Arrays.sort(list,Comparator.comparing(f->f.getName().equals("commandline.txt")));
            int n=0;
            for(File f:list){
                String name=f.getName();
                Uri temp=create(root,f,"lc-"+UUID.randomUUID()+"-"+name);
                created.put(name,temp);
                copy(f,temp);
                percent=++n*95/list.length;
            }
            Map<String,Uri> now=children(root);
            if(!Objects.equals(old,now.get("commandline.txt"))||!Arrays.equals(original(old),bytes)||now.containsKey(backupName))
                throw new IOException("Conflict · commandline.txt");
            for(String name:created.keySet())if(!name.equals("commandline.txt")&&now.containsKey(name.toLowerCase(Locale.ROOT)))
                throw new IOException("Conflict · "+name);
            if(old!=null)backup=rename(old,backupName);
            for(Map.Entry<String,Uri> e:created.entrySet()){
                e.setValue(rename(e.getValue(),e.getKey()));
                if(!DocumentsContract.getDocumentId(e.getValue()).endsWith("/"+e.getKey()))throw new IOException("Conflict · "+e.getKey());
            }
            percent=100;
        }catch(Exception e){
            boolean failed=false;
            for(Uri doc:created.values())try{if(!DocumentsContract.deleteDocument(resolver,doc))failed=true;}catch(Exception ignored){failed=true;}
            if(backup!=null)try{rename(backup,"commandline.txt");}catch(Exception ignored){failed=true;}
            if(failed)throw new IOException(t("Check the game folder. Backup name ","Проверьте папку игры. Имя резервной копии ")+backupName,e);
            throw e;
        }finally{clean(work);}
    }
}
