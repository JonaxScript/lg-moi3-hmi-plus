"""stubs.py <out dir>: minimal compile-time stand-ins for the supplier widget API.

They hold names and signatures only, no supplier code, and are never packaged. build.py proves
afterwards that every supplier reference of the new classes already exists in a shipped class.
The constants are inlined by javac; the values reproduce the shipped 1.21 bytecode."""
import os,sys
out=sys.argv[1]
W='de.vw.mib.widgets.'; M=W+'models.'; G='de.vw.mib.graphics.'
T={}
def t(name,decl,body=''): T[name]=(decl,body)
t(G+'Color','public class','public static final Color GRAY=null,ORANGE=null,WHITE=null,BLACK=null,RED=null,GREEN=null,YELLOW=null,DARK_GRAY=null;public Color(int v){}')
t(G+'Color4f','public class','public static final Color4f GRAY=null,WHITE=null;public Color4f(float a,float b,float c){}')
t(G+'Rectangle','public class','public int x,y,width,height;')
t(G+'Graphics3D','public interface',G+'drawable.DrawableManager getDrawableManager();')

T[G+'drawable.DrawableException']=('public class','','extends Exception')
t(G+'drawable.Drawable','public interface')
t(G+'drawable.DrawableManager','public interface',G+'drawable.shape.RectangleDrawable createRectangleDrawable() throws DrawableException;')
T[G+'drawable.shape.RectangleDrawable']=('public interface','void draw() throws de.vw.mib.graphics.drawable.DrawableException;void set(int a,int b,int c,int d);void setAlpha(float a);void setColor(de.vw.mib.graphics.Color4f c);void setName(String n);','extends de.vw.mib.graphics.drawable.Drawable')
t(G+'font.FontAttribs','public class','public FontAttribs(){}public FontAttribs(FontAttribs f){}public FontAttribs(String n,int a,int b){}public void setSize(int s){}')
t(G+'image.Image','public class','public Image(){}')
t('de.vw.mib.list.ListItemControl','public interface')
T['de.vw.mib.datapool.LocalListItemControl']=('public class','public LocalListItemControl(int n){}','implements de.vw.mib.list.ListItemControl')
t(W+'event.OutEventListener','public interface')
T[W+'event.OutEventAdapter']=('public class','public OutEventAdapter(){}public void outHMIEventFired(String e){}public void outIntegerEventFired(String e,int i){}','implements OutEventListener')
t(W+'controller.WidgetController','public interface','void addOutEventListener('+W+'event.OutEventListener l);void removeOutEventListener('+W+'event.OutEventListener l);')
T[W+'controller.ListItemController']=('public interface','boolean fire_buttonReleased();','extends WidgetController')
T[W+'controller.DefaultSliderController']=('public class','public DefaultSliderController(){}public void addOutEventListener('+W+'event.OutEventListener l){}public void removeOutEventListener('+W+'event.OutEventListener l){}','implements WidgetController')
t(W+'interfaces.WidgetCloneable','public interface')
t(W+'interfaces.WidgetCloneFactory','public interface','WidgetCloneable createWidgetCloneable(WidgetCloneable s);void destroyWidgetCloneable(WidgetCloneable s);')
t(W+'list.ListItemTransfer','public interface','boolean transferData('+M+'ListItemModel i,int a,int b);')
t(W+'ui.WidgetUI','public interface')
G3='de.vw.mib.graphics.'
T[W+'ui.AbstractWidgetUI']=('public abstract class','public AbstractWidgetUI(){}public abstract void paint(%sGraphics3D g,%sViewModel v,%sWidgetModel w,%sRectangle c,%sRectangle b,boolean d,float a,int e);public void deInit(){}protected static void disposeDrawable(%sdrawable.Drawable d){}protected void logDrawableError(%sdrawable.DrawableException f){}'%(G3,M,M,G3,G3,G3,G3),'implements WidgetUI')
for n in('ButtonUI','SliderUI','StaticImageUI'):
    T[W+'ui.'+n]=('public class','public %s(){}public void paint(%sGraphics3D g,%sViewModel v,%sWidgetModel w,%sRectangle c,%sRectangle b,boolean d,float a,int e){}'%(n,G3,M,M,G3,G3),'extends AbstractWidgetUI')
props='int get_x();int get_y();int get_width();int get_height();void set_x(int v);void set_y(int v);void set_width(int v);void set_height(int v);boolean is_visible();void set_visible(boolean v);boolean is_enabled();void set_enabled(boolean v);boolean is_availableInVariant();void set_availableInVariant(boolean v);void set_layoutable(boolean v);void set_alpha(int v);void set_targetId(int v);String get_name();WidgetModel getParent();'+W+'controller.WidgetController getController();'
t(M+'WidgetModel','public interface',props)
def m(n,ext,b=''): T[M+n]=('public interface',b,'extends '+ext)
m('ContainerModel','WidgetModel','WidgetModel[] getChildren();void setChildren(WidgetModel[] c);')
m('ViewModel','ContainerModel','boolean isCovered();')
m('AbstractButtonModel','WidgetModel','boolean is_interactive();void set_interactive(boolean v);void set_activated(boolean v);')
m('WidgetListModel','ContainerModel','int get_itemCount();int getAbsY();int getFirstVisibleIndex();int getItemHeight(int i);ListItemModel getItemMaster(int i);int getItemY(int i);int getLastVisibleIndex();de.vw.mib.graphics.Rectangle getViewport();')
m('DropDownModel','ContainerModel','WidgetListModel get_dropDownListRef();')
m('ListItemModel','ContainerModel','de.vw.mib.list.ListItemControl getListItemControl();void setListItemControl(de.vw.mib.list.ListItemControl c);')
m('AbstractImageModel','WidgetModel')
m('StaticImageModel','AbstractImageModel','de.vw.mib.graphics.image.Image get_image();')
m('AbstractTextModel','WidgetModel','int ALIGNMENTHORIZONTAL_LEFT=@AH_LEFT@,ALIGNMENTHORIZONTAL_CENTER=@AH_CENTER@;')
m('TextAreaModel','AbstractTextModel','int ALIGNMENTVERTICAL_TOP=@AV_TOP@,ALIGNMENTVERTICAL_CENTER=@AV_CENTER@,LINEBREAKMODE_CHARACTER_ON_TRUNCATION=@LB_COT@,HIDEMODE_NONE=@HM_NONE@,DYNAMICRESIZEDIRECTION_VERTICAL=@DR_VERT@;'
  'de.vw.mib.graphics.font.FontAttribs get_font();void set_font(de.vw.mib.graphics.font.FontAttribs f);String get_text();void set_text(String t);'
  'void set_alignmentHorizontal(int v);void set_alignmentVertical(int v);void set_baselineOffset(int v);void set_colorForeground(de.vw.mib.graphics.Color c);void set_dynamicResizeDirection(int v);void set_dynamicSize(int v);void set_hideMode(int v);void set_lineBreakMode(int v);void set_shorten(boolean v);')
m('SliderModel','ContainerModel','int getScalePosition();de.vw.mib.graphics.Color[] get_colorsProgress();de.vw.mib.graphics.Color[] get_colorsSlider();AbstractImageModel get_imageSliderRef();int get_imageSliderValuePointX();int get_imageSliderValuePointY();de.vw.mib.graphics.image.Image[] get_imagesProgress();de.vw.mib.graphics.image.Image[] get_imagesSlider();int get_orientation();')
import re
def impl(iface,cls=''):
    # concrete bodies for every interface method so subclasses stay instantiable
    seen=[]
    def walk(n):
        d=T[M+n]
        for e in re.findall(r'extends (\w+)',d[2] if len(d)>2 else ''): walk(e)
        for s in d[1].split(';'):
            s=s.strip()
            if s and '=' not in s and s not in seen: seen.append(s)
    walk(iface)
    r=[]
    for s in seen:
        s=re.sub(r'(?<![\w.])(WidgetModel|AbstractImageModel|WidgetListModel|ListItemModel)(?=[\[\] ])',M+r'\1',s)
        ret=s.split('(')[0].rsplit(' ',1)[0]
        v='' if ret=='void' else 'return false;' if ret=='boolean' else 'return 0;' if ret=='int' else 'return null;'
        r.append('public '+s+'{'+v+'}')
    return ''.join(r)
P=W+'params.'
T[P+'WidgetParams']=('public class','public WidgetParams(){}public int x,y,width,height;public boolean layoutable,visible,enabled,availableInVariant;public int alpha;')
T[P+'StaticImageParams']=('public class','public StaticImageParams(){}public de.vw.mib.graphics.Color color;public boolean colorEnabled;public de.vw.mib.graphics.image.Image image;','extends WidgetParams')
T[P+'SliderParams']=('public class','public SliderParams(){}public de.vw.mib.graphics.Color[] colorsProgress,colorsSlider;public '+M+'StaticImageModel imageProgressRef;public '+M+'AbstractImageModel imageSliderRef;public int imageSliderValuePointX,imageSliderValuePointY,orientation,paddingMax,paddingMin,step,touchForwardingMode,value,valueChangeMode,valueMax,valueMin;public de.vw.mib.graphics.image.Image[] imagesProgress,imagesSlider;public boolean interactive,valueChangeInstantly,valueChangeOnlyOnRelease;','extends WidgetParams')
base='public void init(%sWidgetParams p,String n,int i){}public void setUI(%sui.WidgetUI u){}public void setController(%scontroller.WidgetController c){}public void init(%sViewModel v){}public void deInit(){}'%(P,W,W,M)
T[W+'AbstractWidget']=('public abstract class',base+impl('WidgetModel'),'implements '+M+'WidgetModel')
def w(n,iface,b='',extra='',abst=False):
    T[W+n]=('public '+('abstract ' if abst else '')+'class',('' if abst else 'public %s(){}'%n)+impl(iface)+b,'extends AbstractWidget implements '+M+iface+extra)
w('Button','AbstractButtonModel')
w('StaticImage','StaticImageModel')
w('Slider','SliderModel','public void set_interactive(boolean v){}public void set_value(int v){}')
w('ListItem','ListItemModel','public void set_selectedButtonRefs('+M+'AbstractButtonModel[] r){}public void set_effectWidgetRefs('+M+'WidgetModel[] r){}',','+W+'interfaces.WidgetCloneable')
w('AbstractTemplateList','ContainerModel','public int get_itemCount(){return 0;}public int getAbsIndexByListItemDynamicIndex(%sListItemModel m,int i){return 0;}public %sListItemModel getItem(int i){return null;}public boolean is_orderInverted(){return false;}public %sListItemModel getItemMaster(int i){return null;}public %slist.ListItemTransfer getListItemTransfer(){return null;}public void setListItemTransfer(%slist.ListItemTransfer t){}public %sinterfaces.WidgetCloneFactory getWidgetCloneFactory(){return null;}public void setWidgetCloneFactory(%sinterfaces.WidgetCloneFactory f){}public void invalidateList(){}public void setValue(int v){}'%(M,M,M,W,W,W,W),abst=True)
t('com.lge.mib3oi.dsi.base.ServiceManager','public class','public static org.osgi.framework.BundleContext bundleContext;')
t('org.osgi.framework.ServiceReference','public interface')
t('org.osgi.framework.BundleContext','public interface','ServiceReference getServiceReference(String n);Object getService(ServiceReference r);')
const=dict(AH_LEFT='0',AH_CENTER='1',AV_TOP='0',AV_CENTER='1',LB_COT='5',HM_NONE='0',DR_VERT='2')
for name,d in T.items():
    pkg,cls=name.rsplit('.',1); body=re.sub(r'@(\w+)@',lambda k:const[k.group(1)],d[1])
    p=os.path.join(out,*pkg.split('.')); os.makedirs(p,exist_ok=True)
    open(os.path.join(p,cls+'.java'),'w',encoding='utf-8').write('package %s;\n%s %s %s {%s}\n'%(pkg,d[0],cls,d[2] if len(d)>2 else '',body))
print(len(T),'stubs')
