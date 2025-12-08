# Run all region tests
$ErrorActionPreference = "Continue"

$regions = @(1, 2, 3)  # Start with first 3 regions

# Create workload files for each region
foreach ($r in $regions) {
    $workload = @"
<?xml version="1.0" encoding="us-ascii"?>
<MQSim_IO_Scenarios>
    <IO_Scenario>
        <IO_Flow_Parameter_Set_Trace_Based>
            <Priority_Class>HIGH</Priority_Class>
            <Device_Level_Data_Caching_Mode>WRITE_CACHE</Device_Level_Data_Caching_Mode>
            <Channel_IDs>0,1,2,3,4,5,6,7</Channel_IDs>
            <Chip_IDs>0,1,2,3</Chip_IDs>
            <Die_IDs>0,1</Die_IDs>
            <Plane_IDs>0,1</Plane_IDs>
            <Initial_Occupancy_Percentage>85</Initial_Occupancy_Percentage>
            <File_Path>traces/region${r}_tectonic.trace</File_Path>
            <Percentage_To_Be_Executed>100</Percentage_To_Be_Executed>
            <Relay_Count>1</Relay_Count>
            <Time_Unit>NANOSECOND</Time_Unit>
        </IO_Flow_Parameter_Set_Trace_Based>
    </IO_Scenario>
</MQSim_IO_Scenarios>
"@
    $workload | Set-Content "workload_region${r}.xml"
}

# Set FLIN config
(Get-Content ssdconfig.xml) -replace 'WEAR_AWARE', 'FLIN' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>', '<GC_Block_Selection_Policy>RGA</GC_Block_Selection_Policy>' | Set-Content ssdconfig.xml

# Run FLIN tests
foreach ($r in $regions) {
    Write-Host "`n=== FLIN on Region $r ===" -ForegroundColor Cyan
    .\MQSim.exe -i ssdconfig.xml -w "workload_region${r}.xml"
    Copy-Item "workload_region${r}_scenario_1.xml" "Results_FLIN_R${r}_Final.xml" -Force
}

# Set WEAR_AWARE config
(Get-Content ssdconfig.xml) -replace 'FLIN', 'WEAR_AWARE' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>RGA</GC_Block_Selection_Policy>', '<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>' | Set-Content ssdconfig.xml

# Run WEAR_AWARE tests
foreach ($r in $regions) {
    Write-Host "`n=== WEAR_AWARE on Region $r ===" -ForegroundColor Green
    .\MQSim.exe -i ssdconfig.xml -w "workload_region${r}.xml"
    Copy-Item "workload_region${r}_scenario_1.xml" "Results_WEAR_R${r}_Final.xml" -Force
}

Write-Host "`n=== All tests completed! ===" -ForegroundColor Yellow

