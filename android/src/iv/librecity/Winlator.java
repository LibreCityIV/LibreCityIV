package iv.librecity;

import android.content.*;
import android.content.pm.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;

/** Winlator's external shortcut launch is specific to the Bionic/Ludashi family.
 * Other apps never receive a shortcut, a grant, or an arbitrary executable. */
final class Winlator {
    static final String PROVIDER="com.android.externalstorage.documents";
    private static final String BIONIC="com.winlator.cmod.";
    private static final String STOCK="com.winlator";
    private static final String[][] EDITIONS={
        {"com.winlator.vanilla","Winlator Vanilla"},
        {"com.winlator.cmod","Winlator Cmod"},
        {"com.ludashi.benchmark","Winlator Ludashi"},
        {"com.tencent.ig","Winlator RedMagic"},
        {STOCK,"Winlator"}
    };
    private final MainActivity ui;
    private final ContentResolver resolver;
    private final SharedPreferences prefs;
    private final PackageManager pm;
    private volatile Uri installer;
    private volatile String installerPath;
    private static final String PREF="winlator";

    Winlator(MainActivity ui){
        this.ui=ui;
        resolver=ui.getContentResolver();
        pm=ui.getPackageManager();
        prefs=ui.getSharedPreferences(PREF,Context.MODE_PRIVATE);
    }
    static Uri initial(boolean folder){
        return DocumentsContract.buildDocumentUri(PROVIDER,"primary:Download"+(folder?"/GTAIV":""));
    }
    private static String primary(Uri doc){
        if(doc==null || !"content".equals(doc.getScheme()) || !PROVIDER.equals(doc.getAuthority()))return "";
        String id=DocumentsContract.getDocumentId(doc);
        return id.startsWith("primary:")?id.substring(8):"";
    }
    private static String disk(String relative){
        return new File(Environment.getExternalStorageDirectory(),relative).getAbsolutePath();
    }
    private boolean exported(String pkg,String name){
        try{
            ActivityInfo info=pm.getActivityInfo(new ComponentName(pkg,name),0);
            return info.enabled && info.applicationInfo.enabled && info.exported && info.permission==null;
        }catch(PackageManager.NameNotFoundException|SecurityException e){return false;}
    }
    private static String main(String pkg){return (pkg.equals(STOCK)?STOCK+".":BIONIC)+"MainActivity";}
    private JSONArray apps()throws JSONException{
        JSONArray all=new JSONArray();
        for(String[] pair:EDITIONS){
            String pkg=pair[0];
            // Some variants share package names with unrelated Android apps.
            if(!exported(pkg,main(pkg)))continue;
            boolean direct=!pkg.equals(STOCK)&&Build.VERSION.SDK_INT>=29&&exported(pkg,BIONIC+"XServerDisplayActivity");
            boolean folder=false;
            if(pkg.equals(STOCK)){
                try{
                    String ver=pm.getPackageInfo(pkg,0).versionName;
                    folder=ver!=null&&ver.matches("11[.]3([. -].*)?");
                }catch(PackageManager.NameNotFoundException ignored){}
            }
            all.put(new JSONObject().put("id",pkg).put("name",pair[1]).put("direct",direct).put("folder",folder)
                .put("container",prefs.getInt("container-"+pkg,1)).put("first",prefs.getBoolean("first-"+pkg,false)));
        }
        return all;
    }

    void pickInstaller(){
        Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            .putExtra(DocumentsContract.EXTRA_INITIAL_URI,initial(false));
        ui.startActivityForResult(pick,45);
    }
    void selected(Uri file){
        installer=null;installerPath="";
        String error="";
        try{
            String path=primary(file);
            // The Downloads provider sometimes returns a raw path instead of a tree document.
            if(path.isEmpty()&&"com.android.providers.downloads.documents".equals(file.getAuthority())){
                String id=DocumentsContract.getDocumentId(file);
                String prefix="raw:"+disk("Download")+"/";
                if(id.startsWith(prefix))path="Download/"+id.substring(prefix.length());
            }
            if(path.isEmpty())error="storage";
            else if(!path.toLowerCase(Locale.ROOT).endsWith(".exe"))error="exe";
            else if(!LaunchSpec.safe(path))error="path";
            else{
                try(Cursor c=resolver.query(file,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
                    if(c==null||!c.moveToFirst()||!path.substring(path.lastIndexOf('/')+1).equals(c.getString(0)))throw new IOException();
                }
                installer=file;installerPath=path;
            }
        }catch(Exception e){error="storage";}
        ui.callback("installChosen",error);
    }

    private JSONObject target(boolean setup)throws Exception{
        JSONObject out=new JSONObject();
        if(setup){
            if(installer!=null)out.put("relative",installerPath);
            return out;
        }
        Uri game=ui.readyGame();
        if(game==null)return out;
        String dir=primary(game);
        if(dir.isEmpty()||!LaunchSpec.safe(dir))return out.put("manual",true);
        Uri record=ui.child(game,"LibreCityIV.json");
        if(record==null||ui.child(game,"GTAIV.exe")==null||ui.child(game,"common")==null||ui.child(game,"pc")==null)
            return out.put("missing",true);
        JSONObject saved;
        try(InputStream in=resolver.openInputStream(record)){
            saved=new JSONObject(MainActivity.profile(new String(MainActivity.read(in,1048576),StandardCharsets.UTF_8))).getJSONObject("saved");
        }
        JSONArray exes=new JSONArray();
        for(String name:LaunchSpec.GAMES){
            Uri child=ui.child(game,name);
            if(child==null)continue;
            String actual=primary(child);
            if(actual.equalsIgnoreCase(dir+"/"+name)&&LaunchSpec.safe(actual))exes.put(actual.substring(dir.length()+1));
        }
        if(exes.length()==0)return out.put("missing",true);
        String exe=exes.getString(0);
        String preferred=prefs.getString("exe-"+dir,"");
        for(int i=0;i<exes.length();i++)if(exes.getString(i).equals(preferred))exe=preferred;
        return out.put("dir",dir).put("relative",dir+"/"+exe).put("exes",exes)
            .put("size",saved.getString("size")).put("version",saved.getString("version"));
    }

    JSONObject info(boolean setup)throws Exception{
        JSONObject result=target(setup);
        JSONArray installed=apps();
        if(installed.length()==0)prefs.edit().putBoolean("needFirst",true).apply();
        return result.put("install",WinlatorInstaller.status()).put("apps",installed).put("preferred",prefs.getString("preferred",""))
            .put("newInstall",prefs.getBoolean("needFirst",false));
    }

    // An app-owned file in shared Downloads is readable by Winlator with its
    // normal storage access. Never execute, edit or reuse a player-supplied link.
    private String saveLink(String contents,boolean setup)throws Exception{
        String key=setup?"setupLink":"gameLink";
        byte[] expected=contents.getBytes(StandardCharsets.UTF_8);
        String prior=prefs.getString(key,"");
        if(!prior.isEmpty()){
            try{
                Uri existing=Uri.parse(prior);
                String relative=checkLink(existing,expected);
                if(relative!=null)return disk(relative);
            }catch(Exception ignored){}
        }
        ContentValues meta=new ContentValues();
        meta.put(MediaStore.MediaColumns.DISPLAY_NAME,setup?"GTA IV Setup.desktop":"GTA IV.desktop");
        meta.put(MediaStore.MediaColumns.MIME_TYPE,"application/octet-stream");
        meta.put(MediaStore.MediaColumns.RELATIVE_PATH,"Download/LibreCity IV/");
        meta.put(MediaStore.MediaColumns.IS_PENDING,1);
        Uri file=resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,meta);
        if(file==null)throw new IOException();
        boolean ok=false;
        try{
            try(OutputStream stream=resolver.openOutputStream(file,"w")){
                if(stream==null)throw new IOException();
                stream.write(expected);
            }
            meta.clear();meta.put(MediaStore.MediaColumns.IS_PENDING,0);
            if(resolver.update(file,meta,null,null)!=1)throw new IOException();
            String relative=checkLink(file,expected);
            if(relative==null)throw new IOException();
            prefs.edit().putString(key,file.toString()).apply();
            ok=true;
            return disk(relative);
        }finally{
            if(!ok)resolver.delete(file,null,null);
        }
    }
    private String checkLink(Uri uri,byte[] expected)throws Exception{
        String[] cols={MediaStore.MediaColumns.RELATIVE_PATH,MediaStore.MediaColumns.DISPLAY_NAME};
        try(Cursor row=resolver.query(uri,cols,null,null,null)){
            if(row==null||!row.moveToFirst()||!"Download/LibreCity IV/".equals(row.getString(0)))return null;
            String path=row.getString(0)+row.getString(1);
            if(!LaunchSpec.safe(path))return null;
            try(InputStream in=resolver.openInputStream(uri)){
                if(in==null||!LaunchSpec.matches(new String(expected,StandardCharsets.UTF_8),
                        new String(MainActivity.read(in,4096),StandardCharsets.UTF_8)))return null;
            }
            return path;
        }
    }
    private void start(Intent action){
        ui.runOnUiThread(()->{
            try{ui.startActivity(action.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));}
            catch(ActivityNotFoundException|SecurityException e){ui.callback("wlProblem","open");}
        });
    }
    JSONObject handle(JSONObject args)throws Exception{
        String op=args.getString("op");
        boolean setup=args.optBoolean("setup");
        if("info".equals(op))return info(setup);
        if(Arrays.asList("install","allow","pause","progress").contains(op))return WinlatorInstaller.action(ui,op);
        if("picker".equals(op)){ui.runOnUiThread(this::pickInstaller);return new JSONObject();}
        JSONArray installed=apps();
        String pkg=args.getString("pkg");
        JSONObject app=null;
        for(int i=0;i<installed.length();i++)if(installed.getJSONObject(i).getString("id").equals(pkg))app=installed.getJSONObject(i);
        if(app==null)return new JSONObject().put("problem","open");
        Intent home=new Intent().setClassName(pkg,main(pkg));
        if("home".equals(op)){
            prefs.edit().putString("preferred",pkg).putBoolean("needFirst",false).putBoolean("first-"+pkg,true).apply();
            start(home);return new JSONObject();
        }
        if(!"launch".equals(op))throw new IOException();
        JSONObject target=target(setup);
        int id=args.optInt("container",0);
        if(id<=0||id>9999)return new JSONObject().put("problem","id");
        String path=target.optString("relative");
        if(path.isEmpty())return new JSONObject().put("problem","storage");
        if(setup){
            if(installer==null||!path.equals(args.optString("relative")))return new JSONObject().put("problem","exe");
            try(InputStream in=resolver.openInputStream(installer)){
                if(in==null||in.read()!='M'||in.read()!='Z')return new JSONObject().put("problem","exe");
            }
        }else{
            String exe=args.getString("exe");
            if(!Arrays.asList(LaunchSpec.GAMES).contains(canonical(exe))||ui.child(ui.readyGame(),exe)==null)
                return new JSONObject().put("problem","missing");
            String dir=target.getString("dir");
            path=dir+"/"+exe;
            if(!path.equals(args.optString("relative")))return new JSONObject().put("problem","missing");
            prefs.edit().putString("exe-"+dir,exe).apply();
        }
        LaunchSpec spec=new LaunchSpec(path,id);
        Intent action=home;
        if(app.getBoolean("direct")){
            String link=saveLink(spec.shortcut(target.optString("size"),target.optString("version"),setup),setup);
            action=new Intent().setClassName(pkg,BIONIC+"XServerDisplayActivity")
                .putExtra("shortcut_path",link).putExtra("shortcut_name",setup?"GTA IV Setup":"GTA IV").putExtra("container_id",id);
        }else if(app.getBoolean("folder")){
            action.putExtra("container_id",id).putExtra("start_path",new File(disk(spec.relative)).getParent());
        }
        prefs.edit().putString("preferred",pkg).putInt("container-"+pkg,id).putBoolean("needFirst",false).putBoolean("first-"+pkg,true).apply();
        start(action);
        return new JSONObject();
    }
    private static String canonical(String exe){
        for(String allowed:LaunchSpec.GAMES)if(allowed.equalsIgnoreCase(exe))return allowed;
        return "";
    }
}
