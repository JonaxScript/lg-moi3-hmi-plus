package moi3.performance;

import java.lang.reflect.*;
import java.util.*;

/** Loads the tables and artwork that come from the 1.21 release with the 1.3 classes that read them. */
public final class ResourcesCheck {
    private static int checks;
    private static Object call(String type,String method,Object... args)throws Exception{
        for(Method m:Class.forName(type).getDeclaredMethods())if(m.getName().equals(method)&&m.getParameterCount()==args.length){
            m.setAccessible(true);checks++;return m.invoke(null,args);
        }
        throw new NoSuchMethodException(type+"."+method);
    }
    private static Object field(Object owner,String name)throws Exception{Field f=owner.getClass().getDeclaredField(name);f.setAccessible(true);return f.get(owner);}
    private static void filled(Object values,int least,String what){
        int size=values instanceof Map?((Map<?,?>)values).size():((Collection<?>)values).size();
        checks++;if(size<least)throw new AssertionError(what+": "+size);
    }
    private static Object images(String type)throws Exception{
        Constructor<?> c=Class.forName(type).getDeclaredConstructors()[0];c.setAccessible(true);return c.newInstance(new Object[]{null});
    }
    public static void main(String[] args)throws Exception{
        filled(field(call("moi3.datamonitor.Catalog","embedded"),"entries"),1000,"signal catalogue");
        Object setters=call("moi3.datamonitor.SetterCatalog","embedded");
        for(Field f:setters.getClass().getDeclaredFields())if(!Modifier.isStatic(f.getModifiers())&&(Collection.class.isAssignableFrom(f.getType())||Map.class.isAssignableFrom(f.getType())))
            filled(field(setters,f.getName()),1,"setter catalogue "+f.getName());
        filled(call("moi3.expert.catalogue.MissingControls","all"),100,"expert catalogue");
        filled(call("moi3.expert.dsi.DsiCatalogueControls","load"),100,"DSI catalogue");
        for(String monitor:new String[]{"sportmonitor","offroadmonitor"})filled(field(images("moi3."+monitor+".DialImages"),"pixels"),15,monitor);
        Map<?,?> icons=(Map<?,?>)field(images("moi3.performance.TileIcons"),"pixels");
        for(String name:new String[]{"launchtimer","signalscope","hmimonitor","pictureframe"})if(!icons.containsKey("moi3-tile-icon:"+name))throw new AssertionError(name);
        checks+=4;
        int faces=0;
        for(DialFace face:DialFace.values())if(face!=DialFace.BLANK&&!face.vectorFill()){
            java.io.InputStream in=TileIcons.class.getResourceAsStream("dial-faces/"+face.id+".png");
            if(in==null||PngRgba.read(in).width<1)throw new AssertionError("dial face "+face.id);
            faces++;checks++;
        }
        for(int skin=1;skin<5;skin++)if(HostedTileSkin.bindings(skin)==null)throw new AssertionError("skin "+skin);
        System.out.println("RESOURCES_OK "+checks+" checks, "+icons.size()+" icons, "+faces+" dial faces");
    }
}
