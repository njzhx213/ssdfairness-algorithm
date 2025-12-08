import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_results(filename):
    try:
        tree = ET.parse(filename)
        root = tree.getroot()
        results = {}
        
        # Response time for slowdown fairness
        for flow in root.iter('Host.IO_Flow'):
            min_rt = flow.find('Min_Device_Response_Time')
            max_rt = flow.find('Max_Device_Response_Time')
            if min_rt is not None and max_rt is not None:
                results['min_rt'] = float(min_rt.text)
                results['max_rt'] = float(max_rt.text)
                results['slowdown_fairness'] = results['min_rt'] / results['max_rt']
        
        # BlockManager (real FTL data)
        for bm in root.iter('SSDDevice.BlockManager'):
            total = float(bm.find('Total_Block_Erases').text) if bm.find('Total_Block_Erases') is not None else 0
            if total > 0:
                results['erase_cv'] = float(bm.find('Erase_CV_Percent').text)
                results['max_erase'] = float(bm.find('Max_Block_Erase_Count').text)
                results['min_erase'] = float(bm.find('Min_Block_Erase_Count').text)
                results['spread'] = results['max_erase'] - results['min_erase']
                results['source'] = 'FTL'
        
        # Fallback to TSU
        if 'erase_cv' not in results:
            for tsu in list(root.iter('SSDDevice.TSU_FLIN')) + list(root.iter('SSDDevice.TSU_WearAware')):
                cv = tsu.find('Wear_Distribution_CV')
                if cv is not None:
                    results['erase_cv'] = float(cv.text)
                    results['max_erase'] = float(tsu.find('Max_Erase_Count').text)
                    results['min_erase'] = float(tsu.find('Min_Erase_Count').text)
                    results['spread'] = results['max_erase'] - results['min_erase']
                    results['source'] = 'TSU'
        
        return results
    except Exception as e:
        print(f"Error: {e}")
        return None

# Load all results
print("Loading results...")
data = {}
for r in range(1, 8):
    flin = parse_results(f'Results_FLIN_R{r}.xml')
    wear = parse_results(f'Results_WEAR_R{r}.xml')
    if flin and wear:
        data[r] = {'flin': flin, 'wear': wear}
        src = flin.get('source', 'N/A')
        print(f"R{r}: CV {flin.get('erase_cv',0):.1f}% -> {wear.get('erase_cv',0):.1f}% ({src})")

# Prepare data
regions = [f'R{r}' for r in data.keys()]
x = np.arange(len(regions))

flin_cv = [data[r]['flin']['erase_cv']/100 for r in data.keys()]
wear_cv = [data[r]['wear']['erase_cv']/100 for r in data.keys()]

flin_max = [data[r]['flin']['max_erase'] for r in data.keys()]
wear_max = [data[r]['wear']['max_erase'] for r in data.keys()]

flin_spread = [data[r]['flin']['spread'] for r in data.keys()]
wear_spread = [data[r]['wear']['spread'] for r in data.keys()]

flin_fair = [data[r]['flin']['slowdown_fairness'] for r in data.keys()]
wear_fair = [data[r]['wear']['slowdown_fairness'] for r in data.keys()]

# Plot
fig, axes = plt.subplots(2, 2, figsize=(14, 10))
fig.suptitle('FLIN vs WEAR: All 7 Storage Regions\n(Meta Tectonic Traces, 98% Occupancy, 4.5M Requests)', 
             fontsize=16, fontweight='bold')

bar_width = 0.35
flin_color = '#E07B54'
wear_color = '#5CB85C'

# CV
ax1 = axes[0, 0]
ax1.bar(x - bar_width/2, flin_cv, bar_width, label='FLIN', color=flin_color, edgecolor='darkred')
ax1.bar(x + bar_width/2, wear_cv, bar_width, label='WEAR', color=wear_color, edgecolor='darkgreen')
ax1.set_title('Wear Distribution (CV)\n↓ Lower = More Uniform', fontweight='bold')
ax1.set_ylabel('CV')
ax1.set_xticks(x)
ax1.set_xticklabels(regions)
ax1.legend()
ax1.grid(axis='y', alpha=0.3)
for i, (f, w) in enumerate(zip(flin_cv, wear_cv)):
    ax1.text(i - bar_width/2, f + 0.01, f'{f:.2f}', ha='center', fontsize=8)
    ax1.text(i + bar_width/2, w + 0.01, f'{w:.2f}', ha='center', fontsize=8)

# Max Erase
ax2 = axes[0, 1]
ax2.bar(x - bar_width/2, flin_max, bar_width, label='FLIN', color=flin_color, edgecolor='darkred')
ax2.bar(x + bar_width/2, wear_max, bar_width, label='WEAR', color=wear_color, edgecolor='darkgreen')
ax2.set_title('Maximum Block Erase Count\n↓ Lower = Longer Lifetime', fontweight='bold')
ax2.set_ylabel('Max Erase')
ax2.set_xticks(x)
ax2.set_xticklabels(regions)
ax2.legend()
ax2.grid(axis='y', alpha=0.3)

# Spread
ax3 = axes[1, 0]
ax3.bar(x - bar_width/2, flin_spread, bar_width, label='FLIN', color=flin_color, edgecolor='darkred')
ax3.bar(x + bar_width/2, wear_spread, bar_width, label='WEAR', color=wear_color, edgecolor='darkgreen')
ax3.set_title('Erase Count Spread\n↓ Lower = More Balanced', fontweight='bold')
ax3.set_ylabel('Spread (Max-Min)')
ax3.set_xticks(x)
ax3.set_xticklabels(regions)
ax3.legend()
ax3.grid(axis='y', alpha=0.3)

# Fairness
ax4 = axes[1, 1]
ax4.bar(x - bar_width/2, flin_fair, bar_width, label='FLIN', color=flin_color, edgecolor='darkred')
ax4.bar(x + bar_width/2, wear_fair, bar_width, label='WEAR', color=wear_color, edgecolor='darkgreen')
ax4.set_title('Slowdown Fairness (min/max RT)\n↑ Higher = Fairer', fontweight='bold')
ax4.set_ylabel('Fairness')
ax4.set_xticks(x)
ax4.set_xticklabels(regions)
ax4.legend()
ax4.grid(axis='y', alpha=0.3)

plt.tight_layout()
plt.savefig('thesis_7regions_chart.png', dpi=150, bbox_inches='tight')
print("\nChart saved to thesis_7regions_chart.png")

# Summary
print("\n" + "="*70)
print("RESULTS SUMMARY")
print("="*70)
for i, r in enumerate(data.keys()):
    cv_imp = (1 - wear_cv[i]/flin_cv[i])*100 if flin_cv[i] > 0 else 0
    max_imp = (1 - wear_max[i]/flin_max[i])*100 if flin_max[i] > 0 else 0
    src = data[r]['flin'].get('source', 'N/A')
    print(f"R{r} ({src}): CV {cv_imp:+.1f}%, Max Erase {max_imp:+.1f}%")

