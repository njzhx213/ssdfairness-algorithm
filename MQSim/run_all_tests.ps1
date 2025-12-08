# Run all region tests for FLIN and WEAR_AWARE
$ErrorActionPreference = "Continue"

Write-Host "=============================================="
Write-Host "Starting Full Multi-Region Test Suite"
Write-Host "=============================================="

# Test 1: FLIN on Region 1 (already have results, skip if exists)
if (-not (Test-Path "Results_FLIN_R1.xml")) {
    Write-Host "`n[1/6] FLIN on Region 1..."
    # Configure FLIN
    (Get-Content ssdconfig.xml) -replace '<Transaction_Scheduling_Policy>WEAR_AWARE</Transaction_Scheduling_Policy>', '<Transaction_Scheduling_Policy>FLIN</Transaction_Scheduling_Policy>' | Set-Content ssdconfig.xml
    (Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>', '<GC_Block_Selection_Policy>RGA</GC_Block_Selection_Policy>' | Set-Content ssdconfig.xml
    .\MQSim.exe -i ssdconfig.xml -w workload_full_trace.xml
    Copy-Item workload_full_trace_scenario_1.xml Results_FLIN_R1.xml -Force
} else {
    Write-Host "`n[1/6] FLIN Region 1 - Using existing results"
    Copy-Item Results_FLIN_Real.xml Results_FLIN_R1.xml -Force
}

# Test 2: FLIN on Region 2
Write-Host "`n[2/6] FLIN on Region 2..."
.\MQSim.exe -i ssdconfig.xml -w workload_region2.xml
Copy-Item workload_region2_scenario_1.xml Results_FLIN_R2.xml -Force

# Test 3: FLIN on Region 5
Write-Host "`n[3/6] FLIN on Region 5..."
.\MQSim.exe -i ssdconfig.xml -w workload_region5.xml
Copy-Item workload_region5_scenario_1.xml Results_FLIN_R5.xml -Force

# Configure WEAR_AWARE
Write-Host "`nSwitching to WEAR_AWARE configuration..."
(Get-Content ssdconfig.xml) -replace '<Transaction_Scheduling_Policy>FLIN</Transaction_Scheduling_Policy>', '<Transaction_Scheduling_Policy>WEAR_AWARE</Transaction_Scheduling_Policy>' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>RGA</GC_Block_Selection_Policy>', '<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>' | Set-Content ssdconfig.xml

# Test 4: WEAR_AWARE on Region 1
if (-not (Test-Path "Results_WEAR_R1.xml")) {
    Write-Host "`n[4/6] WEAR_AWARE on Region 1..."
    .\MQSim.exe -i ssdconfig.xml -w workload_full_trace.xml
    Copy-Item workload_full_trace_scenario_1.xml Results_WEAR_R1.xml -Force
} else {
    Write-Host "`n[4/6] WEAR_AWARE Region 1 - Using existing results"
    Copy-Item Results_WEAR_AWARE_ThesisFormula.xml Results_WEAR_R1.xml -Force
}

# Test 5: WEAR_AWARE on Region 2
Write-Host "`n[5/6] WEAR_AWARE on Region 2..."
.\MQSim.exe -i ssdconfig.xml -w workload_region2.xml
Copy-Item workload_region2_scenario_1.xml Results_WEAR_R2.xml -Force

# Test 6: WEAR_AWARE on Region 5
Write-Host "`n[6/6] WEAR_AWARE on Region 5..."
.\MQSim.exe -i ssdconfig.xml -w workload_region5.xml
Copy-Item workload_region5_scenario_1.xml Results_WEAR_R5.xml -Force

Write-Host "`n=============================================="
Write-Host "All tests completed!"
Write-Host "=============================================="
Write-Host "Results saved to:"
Write-Host "  - Results_FLIN_R1.xml, Results_FLIN_R2.xml, Results_FLIN_R5.xml"
Write-Host "  - Results_WEAR_R1.xml, Results_WEAR_R2.xml, Results_WEAR_R5.xml"

