package moi3.performance;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/** Runs the shipped setting classes on a desktop JVM and writes every CarPlay scene for the C parser check. */
public final class CarplaySettingsCheck {
    private static int checks;
    private static void check(boolean ok,String what){checks++;if(!ok)throw new AssertionError(what);}
    private static String text(Path file)throws IOException{return new String(Files.readAllBytes(file),StandardCharsets.US_ASCII);}
    private static void write(Path file,String text)throws IOException{Files.write(file,text.getBytes(StandardCharsets.US_ASCII));}
    private static boolean refused(int kind,int index){try{MapSourceSettings.select(kind,index);return false;}catch(IOException expected){return expected.getMessage().startsWith("reopen settings");}}

    public static void main(String[] args)throws Exception{
        Path root=Paths.get(args[0]),ready=root.resolve("ready"),legacy=root.resolve("map-sources.ini"),
            selection=root.resolve("map-selection.ini"),carplay=root.resolve("carplay.ini");
        System.setProperty("moi3.oncar","true");
        System.setProperty("moi3.cluster.settings.file",root.resolve("cluster.ini").toString());
        System.setProperty("moi3.carplay.ready.file",ready.toString());
        final int cluster=MapSourceSettings.CLUSTER,tile=MapSourceSettings.TILE,cp=MapSourceSettings.CARPLAY,aa=MapSourceSettings.ANDROID_AUTO,nav=MapSourceSettings.NATIVE;

        // Without the worker: the 1.21 contract, one file and two sources.
        write(legacy,"cluster=android_auto\nnavigation_tile=native_navigation\n");
        MapSourceSettings.reload();
        check(!MapSourceSettings.carplayAvailable()&&MapSourceSettings.count(cluster)==2&&MapSourceSettings.count(tile)==2,"two sources");
        check(MapSourceSettings.selected(cluster)==aa&&!MapSourceSettings.select(cluster,cp),"CarPlay refused without worker");
        check(MapSourceSettings.select(cluster,nav)&&text(legacy).equals("cluster=native_navigation\nnavigation_tile=native_navigation\n")&&!Files.exists(selection),"legacy file only");
        check(!CarplaySettings.available()&&!CarplaySettings.enabled(CarplaySettings.PAGE)&&!CarplaySettings.enabled(CarplaySettings.PRESET),"CarPlay page unavailable");
        check(!CarplayTrialSettings.offered()&&!ClusterMapSettings.enabled(CarplayTrialSettings.KIND),"no trial without its receiver");
        for(int page:new int[]{HmiPlusSettings.STARTSCREEN,HmiPlusSettings.RESOURCES})check(!HmiPlusSettings.offered(page),"no transfer page without its installer "+page);

        // The worker appears while the view is open: no write until settings were reloaded.
        write(ready,"1\n");
        check(refused(cluster,aa),"reopen after availability change");
        ClusterMapSettings.reload();CarplaySettings.reload();
        check(MapSourceSettings.carplayAvailable()&&MapSourceSettings.count(cluster)==3&&MapSourceSettings.count(tile)==2,"three sources");
        check(MapSourceSettings.selected(cluster)==nav,"existing selection kept");
        check(!CarplaySettings.enabled(CarplaySettings.PAGE),"page follows provider");
        long before=ClusterMapSettings.revision();
        ClusterMapSettings.select(cluster,cp);
        check(ClusterMapSettings.selected(cluster)==cp&&ClusterMapSettings.revision()!=before,"CarPlay selected");
        check(text(selection).equals("cluster=carplay\nnavigation_tile=native_navigation\n"),"selection file");
        check(text(legacy).equals("cluster=native_navigation\nnavigation_tile=native_navigation\n"),"AA guard file untouched by HMI");
        check(CarplaySettings.enabled(CarplaySettings.PAGE)&&!ClusterMapSettings.enabled(ClusterMapSettings.AA_SETTINGS),"page enablement");
        check(MapSourceSettings.select(tile,aa)&&text(selection).equals("cluster=carplay\nnavigation_tile=android_auto\n"),"tile stays independent");
        check(!MapSourceSettings.select(tile,cp),"no CarPlay tile");

        // The worker withdraws, and the user cancels the dormant CarPlay choice.
        Files.delete(ready);
        check(refused(cluster,nav),"reopen after withdrawal");
        ClusterMapSettings.reload();CarplaySettings.reload();
        check(!MapSourceSettings.carplayAvailable()&&MapSourceSettings.selected(cluster)==nav,"projection shown");
        check(MapSourceSettings.select(cluster,nav)&&text(selection).startsWith("cluster=native_navigation\n"),"dormant choice cancelled");
        write(ready,"1\n");ClusterMapSettings.reload();CarplaySettings.reload();ClusterMapSettings.select(cluster,cp);

        // Every kind used by the panel has a label and options, and no kind number is shared.
        Set<Integer> kinds=new HashSet<Integer>();
        for(int[] group:new int[][]{TileSettingsPanel.activeKinds(),ClusterMapSettings.kinds(),{cluster,tile,ClusterMapSettings.AA_SETTINGS,CarplayTrialSettings.KIND,CarplaySettings.PAGE},
                CarplaySettings.kinds(),HmiPlusSettings.kinds(),HmiPlusSettings.creditRows()})for(int kind:group)check(kinds.add(kind),"kind collision "+kind);
        for(int kind:CarplaySettings.kinds()){
            String label=CarplaySettings.label(kind);check(!label.isEmpty()&&!label.startsWith("maps."),"label "+kind+" "+label);
            for(int i=0;i<CarplaySettings.count(kind);i++){String option=CarplaySettings.option(kind,i);check(option!=null&&!option.startsWith("maps."),"option "+kind+":"+i);}
        }
        for(int kind:ClusterMapSettings.kinds())for(int i=0;i<ClusterMapSettings.count(kind);i++)ClusterMapSettings.option(kind,i);
        for(int page:new int[]{ClusterSettingsNavigation.AA_PAGE,ClusterSettingsNavigation.CARPLAY_PAGE,ClusterSettingsNavigation.CARPLAY_SAFE_AREA_PAGE})
            check(!HmiPlusSettings.title(page).startsWith("maps."),"title "+page);

        // Custom insets start from the preset and never overlap.
        check(!CarplaySettings.enabled(CarplaySettings.INSET_LEFT),"insets need custom");
        CarplaySettings.select(CarplaySettings.PRESET,4);
        check(CarplaySettings.enabled(CarplaySettings.INSET_LEFT)&&CarplaySettings.selected(CarplaySettings.INSET_LEFT)==368,"custom starts from preset");
        CarplaySettings.select(CarplaySettings.INSET_LEFT,1000);
        check(CarplaySettings.selected(CarplaySettings.INSET_LEFT)==368,"overlap refused");
        CarplaySettings.select(CarplaySettings.INSET_LEFT,100);CarplaySettings.reload();
        check(CarplaySettings.selected(CarplaySettings.INSET_LEFT)==100&&CarplaySettings.selected(CarplaySettings.PRESET)==4,"custom persisted");

        // A broken or hostile file keeps defaults and never throws into the HMI.
        for(String bad:new String[]{"","center=2\n","center=1\npreset=9\ninsets=1,2,3,4\nscene=map,top,u,u,u\n","center=1\ncenter=1\n",
                "center=1\npreset=1\ninsets=400,400,0,0\nscene=map,top,u,u,u\n","center=1\npreset=1\ninsets=0,0,0,0\nscene=map,top,u,u,u,u\n","x"}){
            write(carplay,bad);CarplaySettings.reload();
            check(CarplaySettings.selected(CarplaySettings.PRESET)==1&&CarplaySettings.checked(CarplaySettings.CENTER_MAP),"defaults for "+bad);
        }
        write(carplay,"center=0\npreset=3\ninsets=56,80,368,368\nscene=full,-,1,0,u\n");
        check(true,"replaced behind the HMI");
        CarplaySettings.select(CarplaySettings.PRESET,0);
        check(text(carplay).startsWith("center=0\npreset=3\n"),"foreign change not overwritten");

        // The phone service is not running here. Reconnect must report failure, not throw.
        CarplaySettings.reload();CarplaySettings.select(CarplaySettings.RECONNECT,0);
        check(!CarplaySettings.enabled(CarplaySettings.RECONNECT)&&!CarplaySettings.option(CarplaySettings.RECONNECT,0).isEmpty(),"reconnect reports");

        // Every scene, as "<area> <l> <t> <w> <h> <url>\0<file>\0" for the worker's own parser.
        ByteArrayOutputStream cases=new ByteArrayOutputStream();
        String[] views={"","/map","/instructioncard"},sides={"&maneuverLayout=leftAligned","&maneuverLayout=rightAligned","&maneuverLayout=topAligned",""},features={"user","yes","no"};
        int[][] insets={{56,80,368,368},{0,0,0,0},{479,0,1279,0},{0,479,0,1279},{10,20,300,700}};
        for(int[] inset:insets)for(int center=0;center<2;center++)for(int preset=0;preset<5;preset++)for(int view=0;view<3;view++)for(int side=0;side<4;side++)
            for(int f=0;f<27;f++){
                int speed=f%3,compass=f/3%3,eta=f/9;
                String file=CarplaySettings.serialize(center==1,preset,inset,new int[]{view,side,speed,compass,eta});
                int left=inset[2],width=1280-inset[2]-inset[3];if(center==1&&width>440){left=420;width=440;}
                int area=preset==4?7:preset;if(center==1&&area<3)area+=4;
                String expected=area+" "+left+" "+inset[0]+" "+width+" "+(480-inset[0]-inset[1])+" maps:/car/instrumentcluster"+views[view]
                    +"?showETA="+features[eta]+sides[side]+"&showSpeedLimit="+features[speed]+"&showCompass="+features[compass];
                cases.write((expected+"\0"+file+"\0").getBytes(StandardCharsets.US_ASCII));
            }
        Files.write(root.resolve("cases.bin"),cases.toByteArray());
        write(selection,"cluster=carplay\nnavigation_tile=android_auto\n");
        System.out.println("CARPLAY_SETTINGS_OK "+checks+" checks");
    }
}
