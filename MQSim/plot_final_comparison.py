import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_results(filename):
    """Parse XML results with correct slowdown fairness calculation."""
    try:
        tree = ET.parse(filename)
        root = tree.getroot()
        
        results = {}
        
        # Get response time stats for slowdown fairness
        for flow in root.iter('Host.IO_Flow'):
            min_rt = flow.find('Min_Device_Response_Time')
            max_rt = flow.find('Max_Device_Response_Time')
            avg_rt = flow.find('Device_Response_Time')
            
            if min_rt is not None and max_rt is not None:
                results['min_response_time'] = float(min_rt.text)
                results['max_response_time'] = float(max_rt.text)
                results['avg_response_time'] = float(avg_rt.text) if avg_rt is not None else 0
                # Slowdown Fairness = min/max (higher = fairer)
                results['slowdown_fairness'] = results['min_response_time'] / results['max_response_time']
        
        # First try BlockManager (real FTL data)
        for bm in root.iter('SSDDevice.BlockManager'):
            total_erases = float(bm.find('Total_Block_Erases').text) if bm.find('Total_Block_Erases') is not None else 0
            if total_erases > 0:  # Only use if GC was triggered
                results['erase_cv'] = float(bm.find('Erase_CV_Percent').text) if bm.find('Erase_CV_Percent') is not None else 0
                results['max_erase'] = float(bm.find('Max_Block_Erase_Count').text) if bm.find('Max_Block_Erase_Count') is not None else 0
                results['min_erase'] = float(bm.find('Min_Block_Erase_Count').text) if bm.find('Min_Block_Erase_Count') is not None else 0
                results['erase_spread'] = results['max_erase'] - results['min_erase']
                results['data_source'] = 'FTL'
        
        # Fall back to TSU stats if no BlockManager data
        if 'erase_cv' not in results:
            for tsu in root.iter('SSDDevice.TSU_FLIN'):
                results['erase_cv'] = float(tsu.find('Wear_Distribution_CV').text) if tsu.find('Wear_Distribution_CV') is not None else 0
                results['max_erase'] = float(tsu.find('Max_Erase_Count').text) if tsu.find('Max_Erase_Count') is not None else 0
                results['min_erase'] = float(tsu.find('Min_Erase_Count').text) if tsu.find('Min_Erase_Count') is not None else 0
                results['erase_spread'] = results['max_erase'] - results['min_erase']
                results['data_source'] = 'TSU'
            
            for tsu in root.iter('SSDDevice.TSU_WearAware'):
                results['erase_cv'] = float(tsu.find('Wear_Distribution_CV').text) if tsu.find('Wear_Distribution_CV') is not None else 0
                results['max_erase'] = float(tsu.find('Max_Erase_Count').text) if tsu.find('Max_Erase_Count') is not None else 0
                results['min_erase'] = float(tsu.find('Min_Erase_Count').text) if tsu.find('Min_Erase_Count') is not None else 0
                results['erase_spread'] = results['max_erase'] - results['min_erase']
                results['data_source'] = 'TSU'
            
        return results
    except Exception as e:
        print(f"Error parsing {filename}: {e}")
        return None

# Load results for all regions
print("Loading results...")
regions_data = {}

for r in [1, 2, 3]:
    flin = parse_results(f'Results_FLIN_R{r}_Final.xml')
    wear = parse_results(f'Results_WEAR_R{r}_Final.xml')
    if flin and wear:
        regions_data[r] = {'flin': flin, 'wear': wear}
        print(f"Region {r} - FLIN: CV={flin.get('erase_cv',0):.2f}%, Fairness={flin.get('slowdown_fairness',0):.4f}")
        print(f"           WEAR: CV={wear.get('erase_cv',0):.2f}%, Fairness={wear.get('slowdown_fairness',0):.4f}")

# Prepare data
regions = [f'Storage Region {r}\n(2019-10)' for r in regions_data.keys()]
x = np.arange(len(regions))

flin_cv = [regions_data[r]['flin']['erase_cv']/100 for r in regions_data.keys()]
wear_cv = [regions_data[r]['wear']['erase_cv']/100 for r in regions_data.keys()]

flin_max = [regions_data[r]['flin']['max_erase'] for r in regions_data.keys()]
wear_max = [regions_data[r]['wear']['max_erase'] for r in regions_data.keys()]

flin_spread = [regions_data[r]['flin']['erase_spread'] for r in regions_data.keys()]
wear_spread = [regions_data[r]['wear']['erase_spread'] for r in regions_data.keys()]

flin_fairness = [regions_data[r]['flin']['slowdown_fairness'] for r in regions_data.keys()]
wear_fairness = [regions_data[r]['wear']['slowdown_fairness'] for r in regions_data.keys()]

# Create figure
fig, axes = plt.subplots(2, 2, figsize=(14, 10))
fig.suptitle('Test Result of Real-World Traces\nFLIN vs WEAR: Storage Trace Comparison\n(Meta Tectonic Traces)', 
             fontsize=18, fontweight='bold', y=0.98)

bar_width = 0.35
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
for bar, val in zip(bars1_flin, flin_cv):
    ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005, f'{val:.3f}', ha='center', va='bottom', fontsize=10, fontweight='bold')
for bar, val in zip(bars1_wear, wear_cv):
    ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005, f'{val:.3f}', ha='center', va='bottom', fontsize=10, fontweight='bold')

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
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 50, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')
for bar, val in zip(bars2_wear, wear_max):
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 50, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')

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
    ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 50, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')
for bar, val in zip(bars3_wear, wear_spread):
    ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 50, f'{int(val)}', ha='center', va='bottom', fontsize=10, fontweight='bold')

# --- Subplot 4: Slowdown Fairness (min/max response time) ---
ax4 = axes[1, 1]
bars4_flin = ax4.bar(x - bar_width/2, flin_fairness, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars4_wear = ax4.bar(x + bar_width/2, wear_fairness, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax4.set_title('Slowdown Fairness\n↑ Higher = Fairer', fontsize=13, fontweight='bold')
ax4.set_ylabel('Slowdown Fairness (min/max)', fontsize=11)
ax4.set_xticks(x)
ax4.set_xticklabels(regions, fontsize=9)
ax4.legend(loc='upper right', fontsize=10)
ax4.set_ylim(0, max(max(flin_fairness), max(wear_fairness)) * 1.3)
ax4.grid(axis='y', alpha=0.3)
for bar, val in zip(bars4_flin, flin_fairness):
    ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.001, f'{val:.4f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
for bar, val in zip(bars4_wear, wear_fairness):
    ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.001, f'{val:.4f}', ha='center', va='bottom', fontsize=9, fontweight='bold')

plt.tight_layout(rect=[0, 0, 1, 0.95])
plt.savefig('thesis_final_chart.png', dpi=150, bbox_inches='tight', facecolor='white')
plt.close()

print("\n" + "="*80)
print("Chart saved to thesis_final_chart.png")
print("="*80)
print("\nResults Summary:")
print("-"*80)
print(f"{'Region':<15} {'Metric':<25} {'FLIN':>12} {'WEAR':>12} {'Improvement':>12}")
print("-"*80)
for i, r in enumerate(regions_data.keys()):
    cv_imp = (1 - wear_cv[i]/flin_cv[i]) * 100 if flin_cv[i] > 0 else 0
    print(f"Region {r:<8} {'CV':<25} {flin_cv[i]:>12.3f} {wear_cv[i]:>12.3f} {cv_imp:>11.1f}%")
    
    max_imp = (1 - wear_max[i]/flin_max[i]) * 100 if flin_max[i] > 0 else 0
    print(f"{'':<15} {'Max Erase':<25} {int(flin_max[i]):>12} {int(wear_max[i]):>12} {max_imp:>11.1f}%")
    
    fair_imp = (wear_fairness[i]/flin_fairness[i] - 1) * 100 if flin_fairness[i] > 0 else 0
    print(f"{'':<15} {'Slowdown Fairness':<25} {flin_fairness[i]:>12.4f} {wear_fairness[i]:>12.4f} {fair_imp:>10.1f}%")
    print("-"*80)

