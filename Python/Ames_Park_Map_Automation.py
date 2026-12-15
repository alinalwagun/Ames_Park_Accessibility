# Project: Ames Park Accessibility and Potential Park Sites
# Author: Alina Lwagun | URP 5560 | December 8, 2026
# Email: [enter ISU email]
# Purpose: Build six new thematic maps and layouts from existing analysis.
import arcpy
import os
import csv
import math
import textwrap
import datetime

# 13A: Portable paths and validation
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
outputs = os.path.join(root, 'Outputs')
gdb = os.path.join(outputs, 'Park_Analysis.gdb')
project = os.path.join(root, 'ArcGIS', 'Ames_Park_Accessibility', 'Ames_Park_Accessibility.aprx')
if not os.path.isfile(project) or not arcpy.Exists(gdb):
    raise FileNotFoundError('Original project or analysis geodatabase missing.')
aprx = arcpy.mp.ArcGISProject(project)
if aprx.isReadOnly:
    raise RuntimeError('Close ArcGIS Pro and other Python sessions first.')
if any(m.name.startswith('Revised_') for m in aprx.listMaps()) or any(l.name.startswith('Revised_') for l in aprx.listLayouts()):
    raise RuntimeError('Revised maps already exist. Stop to preserve manual edits.')
required = ['Ames_Boundary_UTM','Public_Parks','Zoning_Ames','Park_Buffer_400m_Ames','Park_Buffer_800m_Ames','Moderate_Access_Areas','Underserved_Areas','Underserved_Census','Residential_Zones','Underserved_Residential','Residential_Priority_Buffer','High_Flood_Risk_Ames','Parcels_Ames','Potentially_Vacant_Parcels','Suitable_Size_Parcels','Potential_Park_Sites']
paths = {n: os.path.join(gdb,n) for n in required}
missing = [p for p in paths.values() if not arcpy.Exists(p)]
if missing:
    raise FileNotFoundError('\n'.join(missing))
with open(os.path.join(outputs,'Park_Accessibility_Summary.csv'),encoding='utf-8-sig') as f:
    stats = {r['Indicator']:float(r['Value']) for r in csv.DictReader(f)}
with arcpy.da.SearchCursor(paths['Potential_Park_Sites'],['SHAPE@','Site_Rank','New_Pop','Site_Acres']) as cur:
    sites = sorted(list(cur),key=lambda r:r[1])
if not sites or len({r[1] for r in sites}) != len(sites):
    raise RuntimeError('Missing or duplicate site ranks.')
sr = arcpy.SpatialReference(26915)
arcpy.env.outputCoordinateSystem = sr
arcpy.env.overwriteOutput = False
# Unique visualization workspace avoids replacing prior outputs.
stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
map_gdb = os.path.join(outputs,'Map_Analysis_'+stamp+'.gdb')
result = arcpy.management.CreateFileGDB(outputs,os.path.basename(map_gdb))
print('Validated original datasets; visualization workspace:',map_gdb)

# 13B: Derived visualization layers (never edit source features)
def create_fc(name, kind, fields):
    result = arcpy.management.CreateFeatureclass(map_gdb,name,kind,spatial_reference=sr)
    path = result.getOutput(0)
    for field, typ in fields:
        result = arcpy.management.AddField(path,field,typ)
    paths[name] = path
    return path

zoning = os.path.join(map_gdb,'Display_Zoning')
result = arcpy.management.CopyFeatures(paths['Zoning_Ames'],zoning)
result = arcpy.management.AddField(zoning,'Map_Zone','TEXT',field_length=150)
res_codes = ['RL','RM','RH','RLP','UCRM','FS-RL','FS-RM','F-VR','F-PRD']
with arcpy.da.UpdateCursor(zoning,['ZONE_','ZONE_LABEL','Map_Zone']) as cur:
    for row in cur:
        row[2] = 'Selected residential zoning' if row[1] in res_codes or row[0]=='Urban Core Residential Medium Density Zone' else (row[0] or 'Unclassified')
        cur.updateRow(row)
paths['Display_Zoning'] = zoning
pop_points = create_fc('Population_Points','POINT',[('Est_Pop','DOUBLE')])
with arcpy.da.SearchCursor(paths['Underserved_Census'],['SHAPE@','Est_Pop']) as src, arcpy.da.InsertCursor(pop_points,['SHAPE@','Est_Pop']) as dst:
    for geom,pop in src:
        if geom and pop and pop > 0:
            dst.insertRow([arcpy.PointGeometry(geom.labelPoint,sr),pop])
fields = [('Site_Rank','LONG'),('New_Pop','LONG')]
points = create_fc('Priority_Points','POINT',fields)
buffers = create_fc('Priority_Buffers','POLYGON',fields)
coverage = create_fc('Potential_New_Coverage','POLYGON',fields)
with arcpy.da.SearchCursor(paths['Underserved_Areas'],['SHAPE@']) as cur:
    gaps = [r[0] for r in cur if r[0]]
with arcpy.da.InsertCursor(points, ['SHAPE@', 'Site_Rank', 'New_Pop']) as pc:
    for geom, rank, pop, acres in sites:
        pc.insertRow([arcpy.PointGeometry(geom.labelPoint, sr), rank, pop])

with arcpy.da.InsertCursor(buffers, ['SHAPE@', 'Site_Rank', 'New_Pop']) as bc:
    for geom, rank, pop, acres in sites:
        buf = geom.buffer(800)
        bc.insertRow([buf, rank, pop])

with arcpy.da.InsertCursor(coverage, ['SHAPE@', 'Site_Rank', 'New_Pop']) as cc:
    for geom, rank, pop, acres in sites:
        buf = geom.buffer(800)
        for gap in gaps:
            if not buf.disjoint(gap):
                overlap = buf.intersect(gap, 4)
                if overlap.area > 0:
                    cc.insertRow([overlap, rank, pop])

print('Visualization layers created.')

# 13C: Map specifications, bottom to top
park = ('Public_Parks','Existing public parks',[35,107,61,100],[24,80,44,100],0.35)
boundary = ('Ames_Boundary_UTM','City boundary',[255,255,255,0],[45,55,50,100],1.2)
gap = ('Underserved_Areas','Beyond 800 m',[231,161,154,45],[190,125,120,30],0.2)
flood = ('High_Flood_Risk_Ames','Mapped special flood hazard',[75,150,220,35],[55,115,165,100],0.45)
res = ('Residential_Zones','Selected residential zoning',[245,223,145,75],[190,165,90,40],0.2)
prelim = ('Suitable_Size_Parcels','Preliminary candidate sites',[50,170,175,100],[0,90,100,100],0.6)
configs = [
('01_Parks_and_Zoning','Existing Parks and Zoning', [('Display_Zoning','Zoning districts',[220,220,220,100],[150,150,150,50],0.15),park,boundary]),
('02_Park_Proximity','Public Park Proximity', [('Underserved_Areas','Beyond 800 m',[231,161,154,100],[0,0,0,0],0),('Moderate_Access_Areas','400-800 m',[245,223,145,100],[0,0,0,0],0),('Park_Buffer_400m_Ames','Within 400 m',[184,221,168,100],[0,0,0,0],0),park,boundary]),
('03_Population_and_Park_Access','Population with Limited Park Access',[gap,('Underserved_Census','Estimated residents by block portion',[210,190,225,100],[140,120,160,50],0.2),park,('Population_Points','Estimated residents (symbols)',None,None,0),boundary]),
('04_Residential_Priority','Residential Zoning and Park Access',[('Zoning_Ames','Other zoning context',[220,220,220,55],[150,150,150,30],0.2),res,('Residential_Priority_Buffer','400 m priority buffer',[255,255,255,0],[65,120,165,100],1),('Underserved_Residential','Residential zoning beyond 800 m',[210,105,65,100],[155,65,35,100],0.5),park,boundary]),
('05_Site_Screening','Preliminary Park Site Screening',[gap,flood,('Parcels_Ames','City-owned parcel inventory',[255,255,255,0],[100,100,100,100],0.6),('Potentially_Vacant_Parcels','Selected parcels with zero building value',[190,170,220,80],[120,95,150,100],0.3),prelim,park,boundary]),
('06_Future_Parks','Future Parks and Potential Benefits',[gap,('Park_Buffer_800m_Ames','Existing 800 m coverage',[184,221,168,65],[0,0,0,0],0),flood,('Potential_New_Coverage','Potential additional coverage',[80,170,215,45],[30,110,160,75],0.4),('Priority_Buffers','Candidate 800 m buffers',[255,255,255,0],[30,110,160,100],0.8),park,('Potential_Park_Sites','Priority site footprints',[0,91,154,100],[0,50,100,100],0.7),('Priority_Points','Potential residents served',None,None,0),boundary])]

def polygon_style(layer,fill,outline,width):
    sym = layer.symbology
    sym.updateRenderer('SimpleRenderer')
    sym.renderer.symbol.color = {'RGB':fill}
    sym.renderer.symbol.outlineColor = {'RGB':outline}
    sym.renderer.symbol.outlineWidth = width
    layer.symbology = sym

def graduated(layer,field,point=False):
    sym = layer.symbology
    sym.updateRenderer('GraduatedSymbolsRenderer' if point else 'GraduatedColorsRenderer')
    sym.renderer.classificationField = field
    sym.renderer.classificationMethod = 'NaturalBreaks'
    sym.renderer.breakCount = min(4,len(sites)) if field=='New_Pop' else 5
    colors = [[242,238,247,100],[216,197,232,100],[182,155,212,100],[133,84,163,100],[81,42,120,100]]
    for i,b in enumerate(sym.renderer.classBreaks):
        if point:
            b.symbol.color = {'RGB':[0,91,154,85] if field=='New_Pop' else [105,65,145,65]}
            b.symbol.size = 5 + i*5
        else:
            b.symbol.color = {'RGB':colors[min(i,4)]}
            b.symbol.outlineWidth = 0.15
        b.label = 'Up to '+format(b.upperBound,'.1f')+' residents'
    layer.symbology = sym

# 13D: Create maps, preserve existing maps and layouts
maps = {}
extent = arcpy.Describe(paths['Ames_Boundary_UTM']).extent
palette = [[221,180,170,100],[175,193,220,100],[207,185,218,100],[190,215,180,100],[235,195,150,100],[170,205,205,100],[220,170,190,100],[205,205,205,100],[185,180,150,100],[170,190,235,100],[220,190,160,100],[185,210,220,100],[205,175,155,100],[170,180,205,100],[200,215,155,100],[230,180,215,100]]
for key,title,specs in configs:
    m = aprx.createMap('Revised_'+key,'MAP')
    m.spatialReference = sr
    try:
        m.addBasemap('Light Gray Canvas')
    except Exception as exc:
        print('Basemap unavailable:',exc)
    previous = None
    for dataset,name,fill,outline,width in specs:
        layer = m.addDataFromPath(paths[dataset])
        layer.name = name
        if previous is not None:
            m.moveLayer(previous,layer,'BEFORE')
        previous = layer
        if fill is not None:
            polygon_style(layer,fill,outline,width)
        if dataset=='Display_Zoning':
            sym = layer.symbology
            sym.updateRenderer('UniqueValueRenderer')
            sym.renderer.fields = ['Map_Zone']
            i = 0
            for group in sym.renderer.groups:
                for item in group.items:
                    if item.values[0][0]=='Selected residential zoning':
                        color = [245,223,145,100]
                    else:
                        color = palette[i % len(palette)]
                        i += 1
                    item.symbol.color = {'RGB':color}
                    item.symbol.outlineWidth = 0.15
            layer.symbology = sym
        elif dataset=='Underserved_Census':
            graduated(layer,'Est_Pop')
        elif dataset=='Population_Points':
            graduated(layer,'Est_Pop',True)
            layer.visible = False  # Alternative view; avoid double encoding by default.
        elif dataset=='Priority_Points':
            graduated(layer,'New_Pop',True)
            if layer.supports('SHOWLABELS'):
                for lc in layer.listLabelClasses():
                    lc.expression = '"Rank " + Text($feature.Site_Rank) + ": " + Text($feature.New_Pop)'
                    lc.visible = True
                layer.showLabels = True
        elif dataset=='High_Flood_Risk_Ames':
            try:
                sym = layer.symbology
                matches = sym.renderer.symbol.listSymbolsFromGallery('*Hatch*')
                if not matches:
                    matches = sym.renderer.symbol.listSymbolsFromGallery('*Diagonal*')
                if matches:
                    sym.renderer.symbol.applySymbolFromGallery(matches[0].name)
                    sym.renderer.symbol.color = {'RGB':[65,130,180,65]}
                    layer.symbology = sym
                else:
                    print('Flood hatch unavailable; using blue fill.')
            except Exception as exc:
                print('Flood hatch unavailable; using blue fill:',exc)
    camera = m.defaultCamera
    camera.setExtent(extent)
    camera.scale *= 1.08
    m.defaultCamera = camera
    maps[key] = m
    print('Map created:',m.name)

# 13E: Layouts with data-driven statistical graphics

def rect(x,y,w,h):
    return arcpy.Polygon(arcpy.Array([arcpy.Point(x,y),arcpy.Point(x+w,y),arcpy.Point(x+w,y+h),arcpy.Point(x,y+h),arcpy.Point(x,y)]))

def txt(layout,x,y,value,size=10,bold=False):
    value = str(value).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
    if bold:
        value = '<BOL>'+value+'</BOL>'
    return aprx.createTextElement(layout,arcpy.Point(x,y),'POINT',value,size,'Arial','Regular')

def bar(layout,x,y,label,value,maximum,color):
    txt(layout,x,y,label,9,True)
    # Text bars are editable layout elements; no external graphics required.
    n = max(1,round(22*value/maximum)) if value>0 else 0
    r,g,b = color
    markup = f'<CLR red="{r}" green="{g}" blue="{b}">'+('■'*n)+'</CLR>'
    aprx.createTextElement(layout,arcpy.Point(x,y-0.19),'POINT',markup,8,'Arial','Regular')

if 'ArcGIS 2D' not in aprx.styles:
    aprx.updateStyles(aprx.styles+['ArcGIS 2D'])
north = aprx.listStyleItems('ArcGIS 2D','NORTH_ARROW','Compass North 1')
scale = aprx.listStyleItems('ArcGIS 2D','SCALE_BAR','Double Alternating Scale Bar 1 Metric')
for key,title,specs in configs:
    layout = aprx.createLayout(11.69,8.27,'INCH','Revised_'+key)
    frame = layout.createMapFrame(rect(.3,1.05,7.75,6.05),maps[key],'Main Map Frame')
    frame.camera.setExtent(extent)
    frame.camera.scale *= 1.08
    txt(layout,.3,7.65,title,22,True)
    txt(layout,.3,7.30,'AMES, IOWA | PARK ACCESSIBILITY STUDY',11)
    legend = layout.createMapSurroundElement(rect(8.3,3.25,3.05,3.8),'LEGEND',frame,name='Map Legend')
    legend.syncNewLayer = False
    names = [s[1] for s in specs if s[0]!='Population_Points']
    for item in list(legend.items):
        if item.name not in names:
            legend.removeItem(item)
    legend.fittingStrategy = 'AdjustFontSize'
    if north:
        arrow = layout.createMapSurroundElement(arcpy.Point(.75,6.6),'NORTH_ARROW',frame,north[0],'North Arrow')
        arrow.elementWidth = .35
    else:
        print('North arrow style missing:',key)
    if scale:
        sb = layout.createMapSurroundElement(rect(.55,1.30,2.6,.3),'SCALE_BAR',frame,scale[0],'Scale Bar')
    else:
        print('Scale bar style missing:',key)
    txt(layout,8.3,3.05,'KEY FINDINGS',12,True)
    if key.startswith('01'):
        txt(layout,8.3,2.65,'Residential districts grouped\nfor display only.',10)
    elif key.startswith('02'):
        for i,(label,stat,color) in enumerate([('Within 400 m','Good park proximity',(90,150,80)),('400-800 m','Moderate park proximity',(205,160,45)),('Beyond 800 m','Underserved city area',(190,95,85))]):
            v = stats[stat]
            bar(layout,8.3,2.72-i*.48,f'{label}: {v:.2f}%',v,100,color)
    elif key.startswith('03'):
        txt(layout,8.3,2.65,f"{stats['Estimated underserved population']:,.0f} residents",19,True)
        txt(layout,8.3,2.20,f"{stats['Underserved population percentage']:.2f}% of estimated population",10)
        txt(layout,8.3,1.75,'Area-weighted 2020 Census estimate.',9)
    elif key.startswith('04'):
        txt(layout,8.3,2.65,f"{stats['Underserved residential land']:.2f}%",22,True)
        txt(layout,8.3,2.15,'Selected residential-zoned land\nbeyond 800 m.',10)
    elif key.startswith('05'):
        count = int(arcpy.management.GetCount(paths['Suitable_Size_Parcels']).getOutput(0))
        txt(layout,8.3,2.65,f'{count} preliminary sites',16,True)
        txt(layout,8.3,2.15,f'{len(sites)} residential-priority sites',12,True)
        txt(layout,8.3,1.70,'Zero building value is not proof\nof vacancy or feasibility.',9)
    else:
        maxpop = max(r[2] for r in sites) or 1
        for i,(_,rank,pop,acres) in enumerate(sites):
            bar(layout,8.3,2.75-i*.38,f'Rank {rank}: {pop:,} people | {acres:.2f} ac',pop,maxpop,(0,91,154))
        txt(layout,8.3,1.05,'Individual benefits may overlap.',9)
    txt(layout,.3,.75,'Alina Lwagun | URP 5560 | Iowa State University',10,True)
    txt(layout,.3,.45,'Sources: Ames parks, zoning, parcels and boundary; 2020 Census; FEMA (as applicable).',8)
    txt(layout,.3,.20,'NAD83 UTM Zone 15N | Straight-line proximity, not walking routes | December 2026',8)
    print('Layout created:',layout.name)

# 13F: Save only after all maps and layouts are created.
aprx.save()
print('SIX REVISED MAPS AND LAYOUTS SAVED SUCCESSFULLY')
print('Original analytical datasets unchanged:',gdb)
print('Review legends, symbol sizes, labels and scale bars before exporting.')
del aprx
