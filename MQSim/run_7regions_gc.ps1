# Run all 7 regions with 98% occupancy + relay to force GC
$ErrorActionPreference = "Continue"

$regions = 1..7

# Create workload files with 98% occupancy and relay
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
            <Initial_Occupancy_Percentage>98</Initial_Occupancy_Percentage>
            <File_Path>traces/region${r}_tectonic.trace</File_Path>
            <Percentage_To_Be_Executed>100</Percentage_To_Be_Executed>
            <Relay_Count>3</Relay_Count>
            <Time_Unit>NANOSECOND</Time_Unit>
        </IO_Flow_Parameter_Set_Trace_Based>
    </IO_Scenario>
</MQSim_IO_Scenarios>
"@
    $workload | Set-Content "workload_r${r}.xml"
}

# FLIN + RGA
(Get-Content ssdconfig.xml) -replace '<Transaction_Scheduling_Policy>WEAR_AWARE</Transaction_Scheduling_Policy>', '<Transaction_Scheduling_Policy>FLIN</Transaction_Scheduling_Policy>' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>', '<GC_Block_Selection_Policy>RGA</GC_Block_Selection_Policy>' | Set-Content ssdconfig.xml

Write-Host "=== FLIN (7 regions, 98% occ, 3x relay) ===" -ForegroundColor Cyan
foreach ($r in $regions) {
    Write-Host "--- FLIN R$r ---"
    .\MQSim.exe -i ssdconfig.xml -w "workload_r${r}.xml"
    Copy-Item "workload_r${r}_scenario_1.xml" "Results_FLIN_R${r}.xml" -Force
}

# WEAR_AWARE
(Get-Content ssdconfig.xml) -replace '<Transaction_Scheduling_Policy>FLIN</Transaction_Scheduling_Policy>', '<Transaction_Scheduling_Policy>WEAR_AWARE</Transaction_Scheduling_Policy>' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>RGA</GC_Block_Selection_Policy>', '<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>' | Set-Content ssdconfig.xml

Write-Host "`n=== WEAR_AWARE (7 regions) ===" -ForegroundColor Green
foreach ($r in $regions) {
    Write-Host "--- WEAR R$r ---"
    .\MQSim.exe -i ssdconfig.xml -w "workload_r${r}.xml"
    Copy-Item "workload_r${r}_scenario_1.xml" "Results_WEAR_R${r}.xml" -Force
}

Write-Host "`n=== DONE ===" -ForegroundColor Magenta

