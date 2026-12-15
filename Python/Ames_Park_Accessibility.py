# Project: Park Accessibility and Potential Sites
# for Future Park Development in Ames, Iowa
# Author: Alina Lwagun
# Date: December 7, 2026
# Email: al2056@iastate.edu
# Course: URP 5560 - GIS Programming and Automation

# Description:
# This script analyzes park accessibility in Ames,
# identifies underserved residential areas, estimates
# underserved population, and identifies potential
# locations for future park development.

# Phase-1 Import required packages

import arcpy
import os
import csv
import math
import requests
import datetime

# PHASE 2: Set Up Portable Project Paths
script_folder = os.path.dirname(os.path.abspath(__file__))
print(script_folder)

project_folder = os.path.dirname(script_folder)
print(project_folder)

raw_data = os.path.join(project_folder, "Raw_Data")
output_folder = os.path.join(project_folder, "Outputs")
print(os.path.isdir(raw_data))
print(os.path.isdir(output_folder))


# PHASE 3: Define and Validate Input Datasets
parks = os.path.join(raw_data, "Ames_Parks_Original.shp")
boundary = os.path.join(raw_data, "Ames_City_Boundary.shp")

zoning = os.path.join(raw_data, "Ames_Zoning_Web_Service.shp")
census = os.path.join(raw_data, "tl_2020_19_tabblock20.shp")

flood_story = os.path.join(raw_data, "story county FEMA map", "S_FLD_HAZ_AR.shp")
flood_boone = os.path.join(raw_data, "Boone County FEMA map", "S_FLD_HAZ_AR.shp")


parcels = os.path.join(raw_data, "Ames_City_Owned_Parcels.shp")


land_cover = os.path.join(raw_data, "Annual_NLCD_LndCov_2025_CU_C1V2_d5a1f887-0fb0-4a68-9d5f-7c42331d2e40.tiff")
print(arcpy.Exists(land_cover))

input_datasets = [parks, boundary, zoning, census, flood_story, flood_boone, parcels, land_cover]

# Validate all required input datasets
missing_datasets = []

for dataset in input_datasets:
    if not arcpy.Exists(dataset):
        missing_datasets.append(dataset)

if missing_datasets:
    raise FileNotFoundError(
        "Missing input datasets:\n" + "\n".join(missing_datasets)
    )
else:
    print("All input datasets are available.")

# PHASE 4: Create Output Geodatabase and Set Environment
gdb = os.path.join(output_folder, "Park_Analysis.gdb")
arcpy.env.overwriteOutput = True

if not arcpy.Exists(gdb):
    gdb_result = arcpy.management.CreateFileGDB(output_folder, "Park_Analysis.gdb")
else:
    print("Output geodatabase already exists.")

arcpy.env.workspace = gdb
spatial_ref = arcpy.SpatialReference(26915)

arcpy.env.outputCoordinateSystem = spatial_ref
print("Output coordinate system:", spatial_ref.name)

# PHASE 5: Download External Data Using Python
park_url = "https://services.arcgis.com/GM5KudYVoaALNBe2/ArcGIS/rest/services/Ames_Park_Rec_ISU_Data/FeatureServer/2/query"
params = {"where": "1=1", "outFields": "*", "returnGeometry": "false", "f": "json"}
response = requests.get(park_url, params=params, timeout=60)
response.raise_for_status()
park_data = response.json()
park_records = park_data.get("features", [])
print("Number of downloaded park records:", len(park_records))

park_attributes = [record["attributes"] for record in park_records]
csv_path = os.path.join(output_folder, "Downloaded_Park_Inventory.csv")

if not park_attributes:
    raise ValueError("No park records were downloaded.")

with open(csv_path, "w", newline="", encoding="utf-8") as csv_file:
    writer = csv.DictWriter(csv_file, fieldnames=list(park_attributes[0].keys()))
    writer.writeheader()
    writer.writerows(park_attributes)

print("Park inventory saved:", csv_path)
print("Records exported:", len(park_attributes))

# PHASE 6: Prepare and Project Spatial Datasets
boundary_projected = os.path.join(gdb, "Ames_Boundary_UTM")
boundary_result = arcpy.management.Project(boundary, boundary_projected, spatial_ref)
print("City boundary projected successfully.")

vector_inputs = [parks, zoning, census, flood_story, flood_boone, parcels]
vector_names = ["Parks_UTM", "Zoning_UTM", "Census_UTM", "Flood_Story_UTM", "Flood_Boone_UTM", "Parcels_UTM"]

for dataset, name in zip(vector_inputs, vector_names):
    projected_result = arcpy.management.Project(dataset, os.path.join(gdb, name), spatial_ref)
    print("Projected:", name)
print("All vector projections completed.")

land_cover_projected = os.path.join(gdb, "Land_Cover_UTM")
raster_result = arcpy.management.ProjectRaster(land_cover, land_cover_projected, spatial_ref, "NEAREST", 30)
    
clip_inputs = ["Zoning_UTM", "Census_UTM", "Flood_Story_UTM", "Flood_Boone_UTM", "Parcels_UTM"]
clip_names = ["Zoning_Ames", "Census_Ames", "Flood_Story_Ames", "Flood_Boone_Ames", "Parcels_Ames"]

area_field_result = arcpy.management.AddField("Census_UTM", "Orig_Area", "DOUBLE")
area_calc_result = arcpy.management.CalculateField("Census_UTM", "Orig_Area", "!shape.area@SQUAREMETERS!", "PYTHON3")

for dataset, name in zip(clip_inputs, clip_names):
    clip_result = arcpy.analysis.Clip(dataset, boundary_projected, os.path.join(gdb, name))
    print("Clipped:", name)
print("All vector clipping completed.")

land_cover_ames = os.path.join(gdb, "Land_Cover_Ames")
raster_clip_result = arcpy.management.Clip(land_cover_projected, "#", land_cover_ames, boundary_projected, "#", "ClippingGeometry")

flood_merged = os.path.join(gdb, "Flood_Hazard_Ames")
merge_result = arcpy.management.Merge(["Flood_Story_Ames", "Flood_Boone_Ames"], flood_merged)

flood_fields = [field.name for field in arcpy.ListFields(flood_merged)]
print("Flood hazard fields:", flood_fields)

flood_categories = set(arcpy.da.SearchCursor(flood_merged, ["FLD_ZONE", "SFHA_TF"]))
print("Flood categories:", flood_categories)

flood_risk = os.path.join(gdb, "High_Flood_Risk_Ames")
flood_select_result = arcpy.analysis.Select(flood_merged, flood_risk, "SFHA_TF = 'T'")

flood_count = arcpy.management.GetCount(flood_risk)
print("Number of high flood risk polygons:", int(flood_count[0]))
    
# PHASE 7: Park Accessibility Analysis
print("Park fields:", [field.name for field in arcpy.ListFields("Parks_UTM")])
park_types = set(arcpy.da.SearchCursor("Parks_UTM", ["PARK_TYPE"]))
print("Available park types:", park_types)
public_parks = os.path.join(gdb, "Public_Parks")
park_select_result = arcpy.analysis.Select("Parks_UTM", public_parks, "PARK_TYPE IN ('Neighborhood Park', 'Community Park', 'Specialized Parks', 'Woodlands')")
buffer_distances = [400, 800]
buffer_names = ["Park_Buffer_400m", "Park_Buffer_800m"]

for distance, name in zip(buffer_distances, buffer_names):
    buffer_result = arcpy.analysis.Buffer(public_parks, name, f"{distance} Meters", dissolve_option="ALL")

for name in buffer_names:
    buffer_clip_result = arcpy.analysis.Clip(name, boundary_projected, name + "_Ames")

underserved = os.path.join(gdb, "Underserved_Areas")
erase_result = arcpy.analysis.PairwiseErase(boundary_projected, "Park_Buffer_800m_Ames", underserved)

moderate_access = os.path.join(gdb, "Moderate_Access_Areas")
moderate_result = arcpy.analysis.PairwiseErase("Park_Buffer_800m_Ames", "Park_Buffer_400m_Ames", moderate_access)

def calculate_area(feature_class):
    return sum(row[0] for row in arcpy.da.SearchCursor(feature_class, ["SHAPE@AREA"]))

total_area = calculate_area(boundary_projected)
good_area = calculate_area("Park_Buffer_400m_Ames")
moderate_area = calculate_area(moderate_access)

def calculate_percentage(area, total):
    return round((area / total) * 100, 2) if total > 0 else 0
underserved_area = calculate_area(underserved)

good_percent = calculate_percentage(good_area, total_area)
moderate_percent = calculate_percentage(moderate_area, total_area)
underserved_percent = calculate_percentage(underserved_area, total_area)
print("Good access (0-400 m):", good_percent, "%")
print("Moderate access (400-800 m):", moderate_percent, "%")
print("Underserved (beyond 800 m):", underserved_percent, "%")
for row in arcpy.da.SearchCursor("Parks_UTM", ["PARK_NAMES", "PARK_TYPE"]):
    print(row)


# PHASE 8: Underserved Residential Areas and Population Analysis
print("Census fields:", [field.name for field in arcpy.ListFields("Census_Ames")])

underserved_census = os.path.join(gdb, "Underserved_Census")
census_clip_result = arcpy.analysis.Clip("Census_Ames", underserved, underserved_census)

pop_field_result = arcpy.management.AddField(underserved_census, "Est_Pop", "DOUBLE")
pop_calc_result = arcpy.management.CalculateField(underserved_census, "Est_Pop", "!POP20! * !shape.area@SQUAREMETERS! / !Orig_Area! if !Orig_Area! > 0 else 0", "PYTHON3")

underserved_population = sum(row[0] for row in arcpy.da.SearchCursor(underserved_census, ["Est_Pop"]))
print("Estimated underserved population:", round(underserved_population))

total_population = sum(row[0] * row[1] / row[2] for row in arcpy.da.SearchCursor("Census_Ames", ["POP20", "SHAPE@AREA", "Orig_Area"]) if row[2] > 0)
print("Estimated total city population:", round(total_population))

population_percent = calculate_percentage(underserved_population, total_population)
print("Percentage of underserved population:", population_percent, "%")

zoning_fields = [field.name for field in arcpy.ListFields("Zoning_Ames")]
print("Zoning fields:", zoning_fields)

zoning_types = set(arcpy.da.SearchCursor("Zoning_Ames", ["ZONE_", "ZONE_LABEL"]))
print("Available zoning categories:", zoning_types)

residential_zones = os.path.join(gdb, "Residential_Zones")
residential_result = arcpy.analysis.Select("Zoning_Ames", residential_zones, "ZONE_LABEL IN ('RL', 'RM', 'RH', 'RLP', 'UCRM', 'FS-RL', 'FS-RM', 'F-VR', 'F-PRD') OR ZONE_ = 'Urban Core Residential Medium Density Zone'")

underserved_residential = os.path.join(gdb, "Underserved_Residential")
residential_clip_result = arcpy.analysis.Clip(residential_zones, underserved, underserved_residential)

total_residential_area = calculate_area(residential_zones)
underserved_residential_area = calculate_area(underserved_residential)

residential_percent = calculate_percentage(underserved_residential_area, total_residential_area)
print("Percentage of underserved residential land:", residential_percent, "%")

# PHASE 9: Potential Park Site Suitability Analysis
print("Parcel fields:", [field.name for field in arcpy.ListFields("Parcels_Ames")])

parcel_types = set(arcpy.da.SearchCursor("Parcels_Ames", ["PropertyCl", "SubClass"]))
print("Available parcel categories:", parcel_types)

parcel_owners = set(row[0] for row in arcpy.da.SearchCursor("Parcels_Ames", ["OwnerName"]))
print("Parcel owners:", parcel_owners)

building_values = set(row[0] for row in arcpy.da.SearchCursor("Parcels_Ames", ["FullBuildi"]))
print("Building values:", sorted(building_values, key=str)[:20])

# Select potentially vacant city-owned parcels
vacant_parcels = os.path.join(gdb, "Potentially_Vacant_Parcels")
vacant_result = arcpy.analysis.Select("Parcels_Ames", vacant_parcels, "FullBuildi = 0 AND OwnerName = 'AMES, CITY OF'")

# Extract parcels in underserved areas
underserved_parcels = os.path.join(gdb, "Underserved_Parcels")
parcel_clip_result = arcpy.analysis.Clip(vacant_parcels, underserved, underserved_parcels)

# Identify mapped areas outside special flood hazard zones
lower_risk = os.path.join(gdb, "Mapped_Lower_Risk")
lower_risk_result = arcpy.analysis.Select(flood_merged, lower_risk, "SFHA_TF = 'F'")

# Screen parcels using flood hazard data
flood_screened = os.path.join(gdb, "Flood_Screened_Parcels")
flood_screen_result = arcpy.analysis.Clip(underserved_parcels, lower_risk, flood_screened)

# Separate disconnected land areas
singlepart_sites = os.path.join(gdb, "Singlepart_Sites")
singlepart_result = arcpy.management.MultipartToSinglepart(flood_screened, singlepart_sites)

# Calculate available site area in acres
acre_field_result = arcpy.management.AddField(singlepart_sites, "Site_Acres", "DOUBLE")
acre_calc_result = arcpy.management.CalculateField(singlepart_sites, "Site_Acres", "!shape.area@ACRES!", "PYTHON3")

# Select sites with at least one acre
suitable_size = os.path.join(gdb, "Suitable_Size_Parcels")
size_result = arcpy.analysis.Select(singlepart_sites, suitable_size, "Site_Acres >= 1")

# Count preliminary suitable sites
site_count = arcpy.management.GetCount(suitable_size)
print("Number of preliminary suitable park sites:", int(site_count[0]))


# Create a 400-meter buffer around underserved residential areas
residential_buffer = os.path.join(gdb, "Residential_Priority_Buffer")
priority_buffer_result = arcpy.analysis.Buffer(underserved_residential, residential_buffer, "400 Meters", dissolve_option="ALL")

# Create a candidate site feature layer
candidate_layer = "candidate_site_layer"
layer_result = arcpy.management.MakeFeatureLayer(suitable_size, candidate_layer)

# Select sites near underserved residential areas
location_result = arcpy.management.SelectLayerByLocation(candidate_layer, "INTERSECT", residential_buffer)
priority_sites = os.path.join(gdb, "Residential_Priority_Sites")

# Save selected candidate sites
priority_result = arcpy.management.CopyFeatures(candidate_layer, priority_sites)
priority_count = arcpy.management.GetCount(priority_sites)

# Display results
print("Sites near underserved residential areas:", int(priority_count[0]))

# Inspect land-cover raster attributes
raster_fields = [field.name for field in arcpy.ListFields(land_cover_ames)]
print("Land cover fields:", raster_fields)

# Validate required raster fields
if "Value" in raster_fields and "Count" in raster_fields:
    with arcpy.da.SearchCursor(land_cover_ames, ["Value", "Count"]) as cursor:
        land_counts = list(cursor)
    print("Land cover cell counts:", land_counts)
else:
    print("Warning: Required land cover fields are missing.")

# Verify original land-cover classification
original_fields = [field.name for field in arcpy.ListFields(land_cover)]
print("Original land cover fields:", original_fields)

# Extract land cover within candidate sites
candidate_land_cover = os.path.join(gdb, "Candidate_Land_Cover")
candidate_raster_result = arcpy.management.Clip(land_cover_ames, "#", candidate_land_cover, priority_sites, "#", "ClippingGeometry")

# Display candidate land-cover cell counts
candidate_fields = [field.name for field in arcpy.ListFields(candidate_land_cover)]

if "Value" in candidate_fields and "Count" in candidate_fields:
    with arcpy.da.SearchCursor(candidate_land_cover, ["Value", "Count"]) as cursor:
        candidate_cover_counts = list(cursor)
    print("Candidate site land cover:", candidate_cover_counts)
else:
    print("Warning: Candidate land cover fields are missing.")


# Create final candidate feature class
final_sites = os.path.join(gdb, "Potential_Park_Sites")
final_copy_result = arcpy.management.CopyFeatures(priority_sites, final_sites)

# Add fields for population benefit and ranking
benefit_field_result = arcpy.management.AddField(final_sites, "New_Pop", "LONG")
rank_field_result = arcpy.management.AddField(final_sites, "Site_Rank", "LONG")

# Store underserved census block information
census_records = list(arcpy.da.SearchCursor(underserved_census, ["SHAPE@", "POP20", "Orig_Area"]))

# Function to estimate newly served population
def estimate_population(site_geometry):
    service_area = site_geometry.buffer(800)
    estimated_population = 0

    for geometry, population, original_area in census_records:
        if original_area > 0 and not service_area.disjoint(geometry):
            overlap = service_area.intersect(geometry, 4)
            estimated_population += population * overlap.area / original_area

    return round(estimated_population)

# Calculate population benefit for each candidate
with arcpy.da.UpdateCursor(final_sites, ["SHAPE@", "New_Pop"]) as cursor:
    for row in cursor:
        row[1] = estimate_population(row[0])
        cursor.updateRow(row)

# Sort candidate sites by population benefit and acreage
ranking_fields = ["OID@", "New_Pop", "Site_Acres"]
site_records = list(arcpy.da.SearchCursor(final_sites, ranking_fields))
ranked_sites = sorted(site_records, key=lambda row: (-row[1], -row[2], row[0]))

# Assign ranking values
site_ranks = {row[0]: rank for rank, row in enumerate(ranked_sites, 1)}

with arcpy.da.UpdateCursor(final_sites, ["OID@", "Site_Rank"]) as cursor:
    for row in cursor:
        row[1] = site_ranks[row[0]]
        cursor.updateRow(row)

# Display final candidate ranking
print("\nFINAL POTENTIAL PARK SITE RANKING")

for rank, site in enumerate(ranked_sites, 1):
    print("Rank:", rank, "| Site ID:", site[0], "| Estimated new population served:", site[1], "| Acres:", round(site[2], 2))

print("Phase 9 completed successfully.")

# PHASE 10: Export Final Analysis Results

# Prepare accessibility summary
summary_data = [
    ["Indicator", "Value", "Unit"],
    ["Estimated total population", round(total_population), "People"],
    ["Estimated underserved population", round(underserved_population), "People"],
    ["Underserved population percentage", population_percent, "Percent"],
    ["Good park proximity", good_percent, "Percent"],
    ["Moderate park proximity", moderate_percent, "Percent"],
    ["Underserved city area", underserved_percent, "Percent"],
    ["Underserved residential land", residential_percent, "Percent"],
    ["Preliminary candidate sites", int(site_count[0]), "Sites"],
    ["Priority candidate sites", int(priority_count[0]), "Sites"]
]

# Export accessibility summary to CSV
summary_csv = os.path.join(output_folder, "Park_Accessibility_Summary.csv")

with open(summary_csv, "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerows(summary_data)

print("Accessibility summary exported successfully.")

# Export potential park site ranking
ranking_csv = os.path.join(output_folder, "Potential_Park_Site_Ranking.csv")

with open(ranking_csv, "w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["Rank", "Site_ID", "Area_Acres", "Estimated_New_Population", "Underserved_Population_Reduction_Percent"])

    for rank, site in enumerate(ranked_sites, 1):
        reduction = calculate_percentage(site[1], underserved_population)
        writer.writerow([rank, site[0], round(site[2], 2), site[1], reduction])

print("Candidate site ranking exported successfully.")
print("Phase 10 completed successfully.")

# PHASE 11: Project Reporting and Output Validation

class ParkAnalysisReport:

    def __init__(self, population, underserved, sites):
        self.population = population
        self.underserved = underserved
        self.sites = sites

    def get_access_percentage(self):
        return calculate_percentage(
            self.population - self.underserved,
            self.population
        )

    def get_average_site_size(self):
        areas = [site[2] for site in self.sites]

        if areas:
            return round(math.fsum(areas) / len(areas), 2)
        else:
            return 0

    def create_report(self):
        report_lines = [
            "AMES PARK ACCESSIBILITY ANALYSIS",
            "Generated: " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "Estimated total population: " + str(round(self.population)),
            "Estimated underserved population: " + str(round(self.underserved)),
            "Population within 800 m of parks: " + str(self.get_access_percentage()) + "%",
            "Number of priority sites: " + str(len(self.sites)),
            "Average candidate size: " + str(self.get_average_site_size()) + " acres"
        ]

        return "\n".join(report_lines)


# Create report object
project_report = ParkAnalysisReport(
    total_population,
    underserved_population,
    ranked_sites
)

# Define report output path
report_path = os.path.join(output_folder, "Park_Analysis_Report.txt")

# Validate and export project results
try:
    required_outputs = [summary_csv, ranking_csv]

    for output_file in required_outputs:
        if not os.path.isfile(output_file):
            raise FileNotFoundError(output_file)

    if not arcpy.Exists(final_sites):
        raise RuntimeError("Final candidate sites are missing.")

    with open(report_path, "w", encoding="utf-8") as file:
        file.write(project_report.create_report())

    print(project_report.create_report())
    print("Phase 11 completed successfully.")

except Exception as error:
    print("Report generation error:", error)
    raise

finally:
    print("Project output validation finished.")
