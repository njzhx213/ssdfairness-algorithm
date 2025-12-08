import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_results(filename):
    try:
        tree = ET.parse(filename)
        root = tree.getroot()
        results = {}
        
        for bm in root.iter('SSDDevice.BlockManager'):
            total = float(bm.find('Total_Block_Erases').text) if bm.find('Total_Block_Erases') is not None else 0
            if total > 0:
                results['erase_cv'] = float(bm.find('Erase_CV_Percent').text)
                results['max_erase'] = float(bm.find('Max_Block_Erase_Count').text)
                results['min_erase'] = float(bm.find('Min_Block_Erase_Count').text)
                results['spread'] = results['max_erase'] - results['min_erase']
                results['source'] = 'FTL'
        
        return results
    except Exception as e:
        print(f"Error: {e}")
        return None

# Load results - only FTL data
print("Loading results (FTL only)...")
data = {}
for r in range(1, 8):
    flin = parse_results(f'Results_FLIN_R{r}.xml')
    wear = parse_results(f'Results_WEAR_R{r}.xml')
    if flin and wear and flin.get('source') == 'FTL':
        data[r] = {'flin': flin, 'wear': wear}
        print(f"R{r}: CV {flin['erase_cv']:.1f}% -> {wear['erase_cv']:.1f}%")

# Prepare data
regions = [f'Region {r}' for r in data.keys()]
x = np.arange(len(regions))

flin_cv = [data[r]['flin']['erase_cv']/100 for r in data.keys()]
wear_cv = [data[r]['wear']['erase_cv']/100 for r in data.keys()]

flin_max = [data[r]['flin']['max_erase'] for r in data.keys()]
wear_max = [data[r]['wear']['max_erase'] for r in data.keys()]

flin_spread = [data[r]['flin']['spread'] for r in data.keys()]
wear_spread = [data[r]['wear']['spread'] for r in data.keys()]

# Plot - 3 subplots only
fig, axes = plt.subplots(1, 3, figsize=(15, 5))
fig.suptitle('Test Result of Real-World Traces\nFLIN vs WEAR: Storage Trace Comparison (Meta Tectonic Traces)', 
             fontsize=14, fontweight='bold', y=1.02)

bar_width = 0.35
flin_color = '#E07B54'
wear_color = '#5CB85C'

# CV
ax1 = axes[0]
b1 = ax1.bar(x - bar_width/2, flin_cv, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
b2 = ax1.bar(x + bar_width/2, wear_cv, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax1.set_title('Wear Distribution (CV)\n↓ Lower = More Uniform', fontsize=11, fontweight='bold')
ax1.set_ylabel('Coefficient of Variation', fontsize=10)
ax1.set_xticks(x)
ax1.set_xticklabels(regions, fontsize=8, rotation=15)
ax1.legend(loc='upper right', fontsize=9)
ax1.set_ylim(0, max(flin_cv) * 1.25)
ax1.grid(axis='y', alpha=0.3)
for i, (f, w) in enumerate(zip(flin_cv, wear_cv)):
    ax1.text(i - bar_width/2, f + 0.15, f'{f:.2f}', ha='center', fontsize=9, fontweight='bold')
    ax1.text(i + bar_width/2, w + 0.15, f'{w:.2f}', ha='center', fontsize=9, fontweight='bold')

# Max Erase
ax2 = axes[1]
b1 = ax2.bar(x - bar_width/2, flin_max, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
b2 = ax2.bar(x + bar_width/2, wear_max, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax2.set_title('Maximum Block Erase Count\n↓ Lower = Longer Lifetime', fontsize=11, fontweight='bold')
ax2.set_ylabel('Max Erase Count', fontsize=10)
ax2.set_xticks(x)
ax2.set_xticklabels(regions, fontsize=8, rotation=15)
ax2.legend(loc='upper right', fontsize=9)
ax2.set_ylim(0, max(flin_max) * 1.25)
ax2.grid(axis='y', alpha=0.3)
for i, (f, w) in enumerate(zip(flin_max, wear_max)):
    ax2.text(i - bar_width/2, f + 0.3, f'{int(f)}', ha='center', fontsize=9, fontweight='bold')
    ax2.text(i + bar_width/2, w + 0.3, f'{int(w)}', ha='center', fontsize=9, fontweight='bold')

# Spread
ax3 = axes[2]
b1 = ax3.bar(x - bar_width/2, flin_spread, bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
b2 = ax3.bar(x + bar_width/2, wear_spread, bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax3.set_title('Erase Count Spread\n↓ Lower = More Balanced', fontsize=11, fontweight='bold')
ax3.set_ylabel('Erase Count Range (Max - Min)', fontsize=10)
ax3.set_xticks(x)
ax3.set_xticklabels(regions, fontsize=8, rotation=15)
ax3.legend(loc='upper right', fontsize=9)
ax3.set_ylim(0, max(flin_spread) * 1.25)
ax3.grid(axis='y', alpha=0.3)
for i, (f, w) in enumerate(zip(flin_spread, wear_spread)):
    ax3.text(i - bar_width/2, f + 0.3, f'{int(f)}', ha='center', fontsize=9, fontweight='bold')
    ax3.text(i + bar_width/2, w + 0.3, f'{int(w)}', ha='center', fontsize=9, fontweight='bold')

plt.tight_layout()
plt.savefig('thesis_final_chart.png', dpi=150, bbox_inches='tight', facecolor='white')
print("\nChart saved to thesis_final_chart.png")

# Summary table
print("\n" + "="*80)
print("                    RESULTS SUMMARY (Real FTL Data)")
print("="*80)
print(f"{'Region':<12} {'CV (FLIN)':<12} {'CV (WEAR)':<12} {'CV Improve':<12} {'Max Improve':<12}")
print("-"*80)
for i, r in enumerate(data.keys()):
    cv_imp = (1 - wear_cv[i]/flin_cv[i])*100
    max_imp = (1 - wear_max[i]/flin_max[i])*100
    print(f"Region {r:<5} {flin_cv[i]:<12.2f} {wear_cv[i]:<12.2f} {cv_imp:<11.1f}% {max_imp:<11.1f}%")
print("-"*80)
avg_cv_imp = np.mean([(1 - wear_cv[i]/flin_cv[i])*100 for i in range(len(flin_cv))])
avg_max_imp = np.mean([(1 - wear_max[i]/flin_max[i])*100 for i in range(len(flin_max))])
print(f"{'AVERAGE':<12} {'':<12} {'':<12} {avg_cv_imp:<11.1f}% {avg_max_imp:<11.1f}%")
print("="*80)

