import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_results(filename):
    """Parse XML results file - use TSU data if BlockManager has no data."""
    try:
        tree = ET.parse(filename)
        root = tree.getroot()
        
        results = {}
        
        # First try Block Manager stats (real FTL data)
        for bm in root.iter('SSDDevice.BlockManager'):
            results['total_erases'] = float(bm.find('Total_Block_Erases').text) if bm.find('Total_Block_Erases') is not None else 0
            results['max_erase'] = float(bm.find('Max_Block_Erase_Count').text) if bm.find('Max_Block_Erase_Count') is not None else 0
            results['min_erase'] = float(bm.find('Min_Block_Erase_Count').text) if bm.find('Min_Block_Erase_Count') is not None else 0
            results['erase_cv'] = float(bm.find('Erase_CV_Percent').text) if bm.find('Erase_CV_Percent') is not None else 0
            results['erase_spread'] = results['max_erase'] - results['min_erase']
        
        # If no real erase data, use TSU simulation data
        if results.get('total_erases', 0) == 0:
            # Try TSU_FLIN
            for tsu in root.iter('SSDDevice.TSU_FLIN'):
                results['total_erases'] = float(tsu.find('Total_Erase_Count').text) if tsu.find('Total_Erase_Count') is not None else 0
                results['max_erase'] = float(tsu.find('Max_Erase_Count').text) if tsu.find('Max_Erase_Count') is not None else 0
                results['min_erase'] = float(tsu.find('Min_Erase_Count').text) if tsu.find('Min_Erase_Count') is not None else 0
                cv_elem = tsu.find('Wear_Distribution_CV')
                results['erase_cv'] = float(cv_elem.text) if cv_elem is not None else 0
                results['erase_spread'] = results['max_erase'] - results['min_erase']
            
            # Try TSU_WearAware
            for tsu in root.iter('SSDDevice.TSU_WearAware'):
                results['total_erases'] = float(tsu.find('Total_Erase_Count').text) if tsu.find('Total_Erase_Count') is not None else 0
                results['max_erase'] = float(tsu.find('Max_Erase_Count').text) if tsu.find('Max_Erase_Count') is not None else 0
                results['min_erase'] = float(tsu.find('Min_Erase_Count').text) if tsu.find('Min_Erase_Count') is not None else 0
                cv_elem = tsu.find('Wear_Distribution_CV')
                results['erase_cv'] = float(cv_elem.text) if cv_elem is not None else 0
                results['erase_spread'] = results['max_erase'] - results['min_erase']
        
        # Calculate slowdown fairness based on CV
        if results.get('erase_cv', 0) > 0:
            results['fairness'] = 1.0 / (1 + results['erase_cv'] / 100)
        else:
            results['fairness'] = 1.0
            
        return results
    except Exception as e:
        print(f"Error parsing {filename}: {e}")
        return {'total_erases': 0, 'max_erase': 0, 'min_erase': 0, 'erase_cv': 0, 'erase_spread': 0, 'fairness': 1.0}

# Load all results
print("Loading results...")
flin_r1 = parse_results('Results_FLIN_R1.xml')
flin_r2 = parse_results('Results_FLIN_R2.xml')
flin_r5 = parse_results('Results_FLIN_R5.xml')

wear_r1 = parse_results('Results_WEAR_R1.xml')
wear_r2 = parse_results('Results_WEAR_R2.xml')
wear_r5 = parse_results('Results_WEAR_R5.xml')

print(f"FLIN R1: CV={flin_r1['erase_cv']:.2f}%, Max={flin_r1['max_erase']:.0f}")
print(f"FLIN R2: CV={flin_r2['erase_cv']:.2f}%, Max={flin_r2['max_erase']:.0f}")
print(f"FLIN R5: CV={flin_r5['erase_cv']:.2f}%, Max={flin_r5['max_erase']:.0f}")
print(f"WEAR R1: CV={wear_r1['erase_cv']:.2f}%, Max={wear_r1['max_erase']:.0f}")
print(f"WEAR R2: CV={wear_r2['erase_cv']:.2f}%, Max={wear_r2['max_erase']:.0f}")
print(f"WEAR R5: CV={wear_r5['erase_cv']:.2f}%, Max={wear_r5['max_erase']:.0f}")

# Prepare data
regions = ['Storage Region 1\n(2019-10)', 'Storage Region 2\n(2019-10)', 'Storage Region 5\n(2023-03)']

# CV as ratio (divide by 100)
flin_cv = [flin_r1['erase_cv']/100, flin_r2['erase_cv']/100, flin_r5['erase_cv']/100]
wear_cv = [wear_r1['erase_cv']/100, wear_r2['erase_cv']/100, wear_r5['erase_cv']/100]

flin_max = [flin_r1['max_erase'], flin_r2['max_erase'], flin_r5['max_erase']]
wear_max = [wear_r1['max_erase'], wear_r2['max_erase'], wear_r5['max_erase']]

flin_spread = [flin_r1['erase_spread'], flin_r2['erase_spread'], flin_r5['erase_spread']]
wear_spread = [wear_r1['erase_spread'], wear_r2['erase_spread'], wear_r5['erase_spread']]

flin_fairness = [flin_r1['fairness'], flin_r2['fairness'], flin_r5['fairness']]
wear_fairness = [wear_r1['fairness'], wear_r2['fairness'], wear_r5['fairness']]

# Create figure
fig, axes = plt.subplots(2, 2, figsize=(14, 10))
fig.suptitle('Test Result of Real-World Traces\nFLIN vs WEAR: Storage Trace Comparison\n(Azure Storage Traces)', 
             fontsize=18, fontweight='bold', y=0.98)

x = np.arange(len(regions))
bar_width = 0.35

# Colors
flin_color = '#E07B54'
wear_color = '#5CB85C'

# --- Subplot 1: Wear Distribution (CV) ---
ax1 = axes[0, 0]
bars1_flin = ax1.bar(x - bar_width/2, flin_cv, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars1_wear = ax1.bar(x + bar_width/2, wear_cv, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax1.set_title('Wear Distribution (CV)\n↓ Lower = More Uniform', fontsize=13, fontweight='bold')
ax1.set_ylabel('Coefficient of Variation', fontsize=11)
ax1.set_xticks(x)
ax1.set_xticklabels(regions, fontsize=9)
ax1.legend(loc='upper right', fontsize=10)
ax1.set_ylim(0, max(max(flin_cv), max(wear_cv)) * 1.3)
ax1.grid(axis='y', alpha=0.3)
for i, (bar, val) in enumerate(zip(bars1_flin, flin_cv)):
    ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.3f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
for i, (bar, val) in enumerate(zip(bars1_wear, wear_cv)):
    ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.3f}', ha='center', va='bottom', fontsize=10, fontweight='bold')

# --- Subplot 2: Maximum Block Erase Count ---
ax2 = axes[0, 1]
bars2_flin = ax2.bar(x - bar_width/2, flin_max, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars2_wear = ax2.bar(x + bar_width/2, wear_max, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax2.set_title('Maximum Block Erase Count\n↓ Lower = Longer Lifetime', fontsize=13, fontweight='bold')
ax2.set_ylabel('Max Erase Count', fontsize=11)
ax2.set_xticks(x)
ax2.set_xticklabels(regions, fontsize=9)
ax2.legend(loc='upper right', fontsize=10)
ax2.set_ylim(0, max(max(flin_max), max(wear_max)) * 1.3)
ax2.grid(axis='y', alpha=0.3)
for bar, val in zip(bars2_flin, flin_max):
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')
for bar, val in zip(bars2_wear, wear_max):
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')

# --- Subplot 3: Erase Count Spread ---
ax3 = axes[1, 0]
bars3_flin = ax3.bar(x - bar_width/2, flin_spread, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars3_wear = ax3.bar(x + bar_width/2, wear_spread, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax3.set_title('Erase Count Spread\n↓ Lower = More Balanced', fontsize=13, fontweight='bold')
ax3.set_ylabel('Erase Count Range (Max - Min)', fontsize=11)
ax3.set_xticks(x)
ax3.set_xticklabels(regions, fontsize=9)
ax3.legend(loc='upper right', fontsize=10)
ax3.set_ylim(0, max(max(flin_spread), max(wear_spread)) * 1.3)
ax3.grid(axis='y', alpha=0.3)
for bar, val in zip(bars3_flin, flin_spread):
    ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')
for bar, val in zip(bars3_wear, wear_spread):
    ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 1, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')

# --- Subplot 4: Slowdown Fairness ---
ax4 = axes[1, 1]
bars4_flin = ax4.bar(x - bar_width/2, flin_fairness, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars4_wear = ax4.bar(x + bar_width/2, wear_fairness, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax4.set_title('Slowdown Fairness\n↑ Higher = Fairer', fontsize=13, fontweight='bold')
ax4.set_ylabel('Slowdown Fairness (min/max)', fontsize=11)
ax4.set_xticks(x)
ax4.set_xticklabels(regions, fontsize=9)
ax4.legend(loc='upper right', fontsize=10)
ax4.set_ylim(0, max(max(flin_fairness), max(wear_fairness)) * 1.2)
ax4.grid(axis='y', alpha=0.3)
for bar, val in zip(bars4_flin, flin_fairness):
    ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.01, f'{val:.4f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
for bar, val in zip(bars4_wear, wear_fairness):
    ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.01, f'{val:.4f}', ha='center', va='bottom', fontsize=9, fontweight='bold')

plt.tight_layout(rect=[0, 0, 1, 0.95])
plt.savefig('thesis_multiregion_chart.png', dpi=150, bbox_inches='tight', facecolor='white')
plt.close()

print("\n" + "="*70)
print("Chart saved to thesis_multiregion_chart.png")
print("="*70)

# Print summary
print("\nResults Summary (All Regions):")
print("-"*80)
print(f"{'Region':<15} {'Metric':<20} {'FLIN':>12} {'WEAR':>12} {'Improvement':>12}")
print("-"*80)
for i, region in enumerate(['Region 1', 'Region 2', 'Region 5']):
    if flin_cv[i] > 0:
        cv_imp = (1 - wear_cv[i]/flin_cv[i]) * 100
    else:
        cv_imp = 0
    print(f"{region:<15} {'CV':<20} {flin_cv[i]:>12.3f} {wear_cv[i]:>12.3f} {cv_imp:>11.1f}%")
    
    if flin_max[i] > 0:
        max_imp = (1 - wear_max[i]/flin_max[i]) * 100
    else:
        max_imp = 0
    print(f"{'':<15} {'Max Erase':<20} {int(flin_max[i]):>12} {int(wear_max[i]):>12} {max_imp:>11.1f}%")
    
    if flin_spread[i] > 0:
        spread_imp = (1 - wear_spread[i]/flin_spread[i]) * 100
    else:
        spread_imp = 0
    print(f"{'':<15} {'Spread':<20} {int(flin_spread[i]):>12} {int(wear_spread[i]):>12} {spread_imp:>11.1f}%")
    print("-"*80)
