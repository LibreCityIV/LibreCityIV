package iv.librecity;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import java.io.*;
import java.util.*;
import org.json.*;

// Only URI trees explicitly selected in the Android system picker are accessible.
final class GameTree {
    private final ContentResolver resolver;
    private final Uri root;
    private final Map<String,Uri> dirs=new HashMap<>();
    private final Map<String,Item> files=new TreeMap<>();
    private final Map<String,String> hashes=new HashMap<>();
    private final boolean full;
    private final MainActivity ui;
    private final String stamp=String.valueOf(System.currentTimeMillis());
    private static String key(String s){return s.toLowerCase(Locale.ROOT);}
    private static String id(Uri u){return DocumentsContract.getDocumentId(u);}
    private static String parent(String s){int i=s.lastIndexOf('/');return i<0?"":s.substring(0,i);}
    private static String name(String s){return s.substring(s.lastIndexOf('/')+1);}
    private static boolean modRoot(String name){
        return Arrays.asList("plugins","update","mods","scripts","cleo").contains(name);
    }
    private static final class Item {
        final String path;
        final Uri doc;
        final long size;
        Item(String path,Uri doc,long size){this.path=path;this.doc=doc;this.size=size;}
    }
    GameTree(MainActivity ui,Uri root,boolean full) {
        this.ui=ui;this.root=root;this.full=full;this.resolver=ui.getContentResolver();
        dirs.put("",root);
    }
    private static boolean descend(String path,boolean copy){
        String top=path.split("/",2)[0];
        if(modRoot(top)||top.equals("librecityiv-mods"))return true;
        if(copy)return Arrays.asList("pc","common","tlad","tbogt","redistributables","installers","rgsc").contains(top);
        return Arrays.asList("common","common/data","pc","pc/models","pc/models/cdimages","pc/textures","pc/audio").contains(path);
    }
    private static boolean include(String path){
        if(path.indexOf('/')>=0)return true;
        return Arrays.asList("gtaiv.exe","playgtaiv.exe","launchgtaiv.exe","gtaencoder.exe","metadata.dat","title.rgl","commandline.txt","librecityiv.json").contains(path)||
               path.matches(".*\\.(asi|dll|ini|cfg|lua|cs|cleo)");
    }
    private void scan(Uri folder,String prefix) throws Exception {
        Uri query=DocumentsContract.buildChildDocumentsUriUsingTree(folder,id(folder));
        String[] cols={Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,Document.COLUMN_MIME_TYPE,Document.COLUMN_SIZE};
        List<Item> nested=new ArrayList<>();
        try(Cursor c=resolver.query(query,cols,null,null,null)){
            if(c==null)throw new IOException("Storage unavailable");
            while(c.moveToNext()){
                String n=c.getString(1),low=key(n);
                if(n.startsWith(".")||low.startsWith("sgta4")||low.startsWith("librecityiv-backup-")||
                   low.contains(".before-libre")||low.endsWith(".bak")||low.endsWith(".dmp")||low.endsWith(".log")||
                   Arrays.asList("saves","savegames","backups","desktop.ini","thumbs.db","settings.cfg").contains(low))continue;
                if(n.contains("/")||n.contains("\\")||n.contains(":"))throw new IOException("Invalid name · "+n);
                String path=prefix+n,k=key(path);
                Uri doc=DocumentsContract.buildDocumentUriUsingTree(root,c.getString(0));
                if(dirs.containsKey(k)||files.containsKey(k))throw new IOException("Duplicate · "+path);
                if(Document.MIME_TYPE_DIR.equals(c.getString(2))){
                    dirs.put(k,doc);
                    if(descend(k,full))nested.add(new Item(path,doc,0));
                }else if(include(k))files.put(k,new Item(path,doc,c.getLong(3)));
            }
        }
        for(Item sub:nested)scan(sub.doc,sub.path+"/");
    }
    private Item require(String path)throws IOException{
        Item item=files.get(path);
        if(item==null||item.size==0)throw new IOException(ui.t("Incomplete installation. Missing ","Неполная установка. Отсутствует ")+path);
        return item;
    }
    private String hash(Uri file)throws Exception{
        return MainActivity.hex(MainActivity.transfer(resolver.openInputStream(file),null));
    }
    private static void write(File path,byte[] content)throws IOException{
        try(FileOutputStream dst=new FileOutputStream(path)){dst.write(content);}
    }
    private void inventory(File work)throws Exception{
        scan(root,"");
        require("gtaiv.exe");require("common/data/gta.dat");require("pc/models/cdimages/vehicles.img");
        if(!dirs.containsKey("pc/audio"))throw new IOException("Missing · pc/audio");
        JSONArray array=new JSONArray();
        for(Map.Entry<String,Item> row:files.entrySet()){
            String path=row.getKey();Item item=row.getValue();
            if(modRoot(path.split("/",2)[0])||!path.contains("/")||path.equals("pc/textures/console_select_menu.wtd")){
                String sha;
                if(path.equals("gtaiv.exe") && item.size<64L*1024*1024){
                    sha=MainActivity.hex(MainActivity.transfer(resolver.openInputStream(item.doc),
                        new FileOutputStream(new File(work,"version.bin"))));
                }else{sha=hash(item.doc);}
                hashes.put(path,sha);
                array.put(new JSONObject().put("path",item.path).put("sha",sha));
            }
        }
        byte[] raw=new byte[0];
        if(files.containsKey("commandline.txt"))try(InputStream in=resolver.openInputStream(files.get("commandline.txt").doc)){
            raw=MainActivity.read(in,65536);
        }
        for(String ext:new String[]{"ini","cfg","json"}){
            String path=ext.equals("json")?"LibreCityIV.json":"plugins/GTAIV.EFLC.FusionFix."+ext;
            Item item=files.get(key(path));
            if(item==null)continue;
            try(InputStream stream=resolver.openInputStream(item.doc)){
                write(new File(work,ext.equals("json")?path:"existing."+ext),MainActivity.read(stream,1024*1024));
            }
        }
        write(new File(work,"original"),raw);
        write(new File(work,"inventory.json"),array.toString().getBytes("UTF-8"));
    }
    private Uri create(Uri parent,String name,boolean dir)throws Exception{
        Uri doc=DocumentsContract.createDocument(resolver,parent,dir?Document.MIME_TYPE_DIR:"application/octet-stream",name);
        if(doc==null)throw new IOException("Cannot create · "+name);
        if(!id(doc).endsWith("/"+name)){
            DocumentsContract.deleteDocument(resolver,doc);
            throw new IOException("Conflict · "+name);
        }
        return doc;
    }
    private Uri folder(Map<String,Uri> tree,String path)throws Exception{
        Uri doc=tree.get(key(path));
        if(doc==null){
            doc=create(folder(tree,parent(path)),name(path),true);tree.put(key(path),doc);
        }
        return doc;
    }
    private Uri rename(Uri file,String name)throws Exception{
        Uri doc=DocumentsContract.renameDocument(resolver,file,name);
        if(doc==null)throw new IOException("Rename · "+name);
        return doc;
    }
    private void copy(InputStream src,Uri dest,String expected)throws Exception{
        String sha=MainActivity.hex(MainActivity.transfer(src,Objects.requireNonNull(resolver.openOutputStream(dest,"w"))));
        if((expected!=null&&!expected.equals(sha))||!hash(dest).equals(sha))throw new IOException("SHA-256 · "+id(dest));
    }
    private InputStream source(File payload,String path)throws Exception{
        if(path.startsWith("@"))return resolver.openInputStream(require(key(path.substring(1))).doc);
        return new FileInputStream(new File(payload,path));
    }
    private void newCopy(Uri target,JSONArray changes,File payload)throws Exception{
        if(target==null||id(target).equals(id(root))||id(target).startsWith(id(root)+"/"))
            throw new IOException(ui.t("Choose a separate destination.","Выберите папку за пределами игры."));
        String finalName="GTAIV-LibreCity-"+stamp;
        Uri scratch=create(target,"lc-partial-"+stamp,true);
        Map<String,Uri> tree=new HashMap<>();tree.put("",scratch);
        Set<String> replaced=new HashSet<>();
        for(int i=0;i<changes.length();i++)replaced.add(key(changes.getJSONObject(i).getString("path")));
        boolean complete=false;
        try{
            int n=0,total=files.size()+changes.length();
            for(Map.Entry<String,Item> row:files.entrySet()){
                ui.step("copy",++n*100/total);
                if(replaced.contains(row.getKey()))continue;
                Item item=row.getValue();
                Uri dst=create(folder(tree,parent(item.path)),name(item.path),false);
                copy(resolver.openInputStream(item.doc),dst,hashes.get(row.getKey()));
            }
            for(int i=0;i<changes.length();i++){
                JSONObject change=changes.getJSONObject(i);
                ui.step("copy",++n*100/total);
                String path=change.getString("path"),source=change.getString("source");
                if(source.isEmpty())continue;
                Uri dst=create(folder(tree,parent(path)),name(path),false);
                copy(source(payload,source),dst,change.getString("sha"));
            }
            Uri ready=rename(scratch,finalName);
            complete=true;
            ui.prepared(ready);
            ui.resultPath=id(ready).substring(id(ready).indexOf(':')+1);
        }finally{
            if(!complete)DocumentsContract.deleteDocument(resolver,scratch);
        }
    }

    private static final class Change {
        String path,sha,old;
        Uri incoming,backup;
    }
    private void apply(JSONArray changes,File payload)throws Exception{
        List<Change> pending=new ArrayList<>();
        boolean saved=false;
        try{
            for(int i=0;i<changes.length();i++){
                ui.step("write",i*90/changes.length());
                JSONObject c=changes.getJSONObject(i);
                Change change=new Change();
                change.path=c.getString("path");change.old=c.getString("old");change.sha=c.getString("sha");
                pending.add(change);
                String source=c.getString("source");
                if(source.isEmpty())continue;
                change.incoming=create(folder(dirs,parent(change.path)),"lc-"+UUID.randomUUID()+".tmp",false);
                copy(source(payload,source),change.incoming,change.sha);
            }
            for(Change c:pending){
                if(!c.old.isEmpty()){
                    Uri old=require(key(c.path)).doc;
                    if(!c.old.equals(hash(old)))throw new IOException("Changed · "+c.path);
                    c.backup=rename(old,name(c.path)+".before-libre-"+stamp+".bak");
                    saved=true;
                }
                if(c.incoming!=null){
                    c.incoming=rename(c.incoming,name(c.path));
                    if(!id(c.incoming).endsWith("/"+name(c.path)))throw new IOException("Conflict · "+c.path);
                }
            }
            ui.backup=saved?"*.before-libre-"+stamp+".bak":"";
            ui.prepared(root);
            ui.resultPath=id(root).substring(id(root).indexOf(':')+1);
        }catch(Exception e){
            boolean failed=false;
            Collections.reverse(pending);
            for(Change c:pending){
                try{
                    if(c.incoming!=null){
                        if(!id(c.incoming).endsWith(".tmp")&&!hash(c.incoming).equals(c.sha))throw new IOException("Changed");
                        if(!DocumentsContract.deleteDocument(resolver,c.incoming))throw new IOException("Delete");
                    }
                    if(c.backup!=null){
                        Uri doc=rename(c.backup,name(c.path));
                        if(!id(doc).endsWith("/"+name(c.path)))failed=true;
                    }
                }catch(Exception conflict){failed=true;}
            }
            if(failed)throw new IOException(ui.t("Check the backup suffix ","Проверьте резервные файлы ")+".before-libre-"+stamp+".bak",e);
            throw e;
        }
    }
    JSONObject run(String json,Uri target,File work)throws Exception{
        inventory(work);
        if(full){
            if(target==null||id(target).equals(id(root))||id(target).startsWith(id(root)+"/"))
                throw new IOException(ui.t("Choose a separate destination.","Выберите папку за пределами игры."));
            long bytes=0;
            for(Item item:files.values())bytes+=Math.max(0L,item.size);
            if(id(target).startsWith("primary:") && bytes>work.getUsableSpace())
                throw new IOException(ui.t("Not enough space for a second copy.","Не хватает места для второй копии."));
        }
        String problem=MainActivity.prepare(json,work.getAbsolutePath(),hashes.get("gtaiv.exe"));
        if(!problem.isEmpty())throw new IOException(problem);
        JSONObject result;
        try(InputStream in=new FileInputStream(new File(work,"result.json"))){
            result=new JSONObject(new String(MainActivity.read(in,16*1024*1024),"UTF-8"));
        }
        ui.basic=result.optBoolean("basic");
        ui.version=result.optString("version");
        if(result.has("review"))return result.getJSONObject("review");
        ui.custom=result.optBoolean("custom");
        JSONArray changes=result.getJSONArray("changes");
        File payload=new File(work,"output");
        if(full)newCopy(target,changes,payload);else apply(changes,payload);
        return null;
    }
}
