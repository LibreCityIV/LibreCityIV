package iv.librecity;

import android.app.Activity;
import android.app.ActivityManager;
import android.graphics.Point;
import android.opengl.*;
import android.os.Build;
import org.json.JSONObject;

final class Hardware {
    static JSONObject current(Activity activity) throws Exception {
        ActivityManager.MemoryInfo info=new ActivityManager.MemoryInfo();
        activity.getSystemService(ActivityManager.class).getMemoryInfo(info);
        Point screen=new Point();
        activity.getWindowManager().getDefaultDisplay().getRealSize(screen);
        return new JSONObject().put("brand",Build.BRAND).put("model",Build.MODEL)
            .put("device",Build.DEVICE).put("chip",Build.VERSION.SDK_INT>=31 ? Build.SOC_MODEL : Build.HARDWARE)
            .put("gpu",renderer()).put("ram",info.totalMem/1048576)
            .put("ratio",Math.max(screen.x,screen.y)/(double)Math.max(1,Math.min(screen.x,screen.y)));
    }

    // Run only on the JavascriptInterface worker thread. No WebGL/network access.
    private static String renderer() {
        if(!EGL14.EGL_NO_CONTEXT.equals(EGL14.eglGetCurrentContext()))return "";
        EGLDisplay d=EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
        if(EGL14.EGL_NO_DISPLAY.equals(d)||!EGL14.eglInitialize(d,null,0,null,0))return "";
        EGLContext ctx=EGL14.EGL_NO_CONTEXT;
        EGLSurface surface=EGL14.EGL_NO_SURFACE;
        try{
            EGLConfig[] cfg=new EGLConfig[1];
            int[] attrs={EGL14.EGL_SURFACE_TYPE,EGL14.EGL_PBUFFER_BIT,EGL14.EGL_RENDERABLE_TYPE,EGL14.EGL_OPENGL_ES2_BIT,EGL14.EGL_NONE};
            if(!EGL14.eglChooseConfig(d,attrs,0,cfg,0,1,new int[1],0)||cfg[0]==null)return "";
            ctx=EGL14.eglCreateContext(d,cfg[0],EGL14.EGL_NO_CONTEXT,new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION,2,EGL14.EGL_NONE},0);
            surface=EGL14.eglCreatePbufferSurface(d,cfg[0],new int[]{EGL14.EGL_WIDTH,1,EGL14.EGL_HEIGHT,1,EGL14.EGL_NONE},0);
            if(!EGL14.eglMakeCurrent(d,surface,surface,ctx))return "";
            return GLES20.glGetString(GLES20.GL_RENDERER);
        }finally{
            EGL14.eglMakeCurrent(d,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_CONTEXT);
            if(!EGL14.EGL_NO_SURFACE.equals(surface))EGL14.eglDestroySurface(d,surface);
            if(!EGL14.EGL_NO_CONTEXT.equals(ctx))EGL14.eglDestroyContext(d,ctx);
            EGL14.eglTerminate(d);
        }
    }
}
