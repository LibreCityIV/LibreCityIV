package iv.librecity;

import java.util.Locale;

/** The only values serialized into a Winlator shortcut are derived locally. */
final class LaunchSpec {
    static final String[] GAMES={"PlayGTAIV.exe","LaunchGTAIV.exe","GTAIV.exe"};
    static final String DOWNLOAD="Download";
    final String relative, dos, name;
    final int container;

    static boolean safe(String relative){
        if(relative==null || relative.isEmpty() || relative.length()>230 ||
           relative.toLowerCase(Locale.ROOT).contains("wine "))return false;
        for(String part:relative.split("/",-1)){
            if(!part.matches("[\\p{L}\\p{N}\\p{M} ._()'+,\\[\\]-]+") || !part.equals(part.trim()) ||
               part.endsWith(".") || part.isEmpty())return false;
        }
        return true;
    }

    // A launch adds usage and filter metadata. Never trust additional command
    // lines, sections or environment entries in an externally writable file.
    static boolean matches(String expected,String actual){
        if(!actual.startsWith(expected))return false;
        String suffix=actual.substring(expected.length());
        for(String line:suffix.split("\n")){
            if(!line.isEmpty()&&!line.matches("(lastRunAt|graphics(FilterMode|PostFXMode|Sharpness|FpsPreset|ColorMode))=[0-9.]+"))return false;
        }
        return true;
    }

    LaunchSpec(String relative,int container){
        if(container<1||container>9999||!safe(relative)||!relative.toLowerCase(Locale.ROOT).endsWith(".exe"))
            throw new IllegalArgumentException("Invalid Winlator target");
        this.relative=relative;
        this.container=container;
        name=relative.substring(relative.lastIndexOf('/')+1);
        String prefix=DOWNLOAD+"/";
        boolean downloads=relative.regionMatches(true,0,prefix,0,prefix.length());
        dos=(downloads?"D:\\":"F:\\")+(downloads?relative.substring(prefix.length()):relative).replace('/','\\');
    }

    String shortcut(String size,String version,boolean installer) {
        String title=installer?"GTA IV Setup":"GTA IV";
        String text="[Desktop Entry]\nName="+title+"\nType=Application\nExec="+dos+"\n\n[Extra Data]\ncontainer_id="+container+"\n";
        if(installer)return text;
        if(!size.matches("[1-9][0-9]{2,3}x[1-9][0-9]{2,3}"))throw new IllegalArgumentException("resolution");
        text+="screenSize="+size+"\n";
        boolean legacy=version.equals("1.0.7.0")||version.equals("1.0.8.0");
        if(legacy||version.startsWith("1.2.0.")){
            text+="dxwrapper=dxvk+vkd3d\nenvVars=WINEDLLOVERRIDES="+(legacy?"xlive":"dinput8")+"=n,b\n";
        }
        return text;
    }
}
