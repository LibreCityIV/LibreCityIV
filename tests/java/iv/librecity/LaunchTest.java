package iv.librecity;

public final class LaunchTest {
    private static void require(boolean value){
        if(!value)throw new AssertionError();
    }
    public static void main(String[] args){
        LaunchSpec game=new LaunchSpec("Download/Игра (1)/GTAIV.exe",2);
        String ce=game.shortcut("1632x1232","1.2.0.59",false);
        require(ce.contains("Exec=D:\\Игра (1)\\GTAIV.exe\n"));
        require(ce.contains("container_id=2\n"));
        require(ce.contains("screenSize=1632x1232\n"));
        require(ce.contains("envVars=WINEDLLOVERRIDES=dinput8=n,b\n"));
        require(ce.contains("dxwrapper=dxvk+vkd3d\n"));
        require(game.shortcut("1280x720","1.0.8.0",false).contains("WINEDLLOVERRIDES=xlive=n,b"));
        require(!game.shortcut("1280x720","",false).contains("envVars"));
        require(LaunchSpec.matches(ce,ce+"lastRunAt=1234\ngraphicsSharpness=40.0\n"));
        require(!LaunchSpec.matches(ce,ce+"envVars=other\n"));
        require(!LaunchSpec.matches(ce,ce+"[Desktop Entry]\nExec=other.exe"));
        LaunchSpec setup=new LaunchSpec("Games/Setup Files/setup.exe",1);
        String install=setup.shortcut("","",true);
        require(install.contains("Exec=F:\\Games\\Setup Files\\setup.exe\n"));
        require(!install.contains("screenSize")&&!install.contains("WINEDLLOVERRIDES"));
        for(String bad:new String[]{"/setup.exe","../setup.exe","Download/setup.exe\nPath=bad", "Download/../setup.exe",
            "Download/game.exe & whoami","game.exe;","Download/a|b.exe","Download/Wine evil.exe","install.msi","D:\\setup.exe"}){
            try {new LaunchSpec(bad,1);throw new AssertionError(bad);}catch(IllegalArgumentException expected){}
        }
        try{new LaunchSpec("setup.exe",0);throw new AssertionError();}catch(IllegalArgumentException expected){}
        try{game.shortcut("1280x720\nExec=other.exe","",false);throw new AssertionError();}catch(IllegalArgumentException expected){}
        System.out.println("Winlator shortcut checks passed");
    }
}
