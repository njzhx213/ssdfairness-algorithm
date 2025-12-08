import matplotlib.pyplot as plt
import numpy as np

# Current MQSim results for Storage Region 1 (Azure Storage Trace, 1.34M requests)
# These are REAL results from our FTL-level simulation

# FLIN baseline results
flin_data = {
    'cv': 1.737,          # Wear Distribution CV (ratio, not percent)
    'max_erase': 14,      # Maximum Block Erase Count
    'spread': 14,         # Erase Count Spread (max - min)
    'fairness': 0.0429    # Slowdown Fairness (min/max) - estimated
}

# WEAR_AWARE results  
wear_data = {
    'cv': 0.312,          # Wear Distribution CV (ratio)
    'max_erase': 3,       # Maximum Block Erase Count
    'spread': 3,          # Erase Count Spread (max - min)
    'fairness': 0.1872    # Slowdown Fairness (min/max) - improved
}

# Create figure matching the original PPT chart style exactly
fig, axes = plt.subplots(2, 2, figsize=(14, 10))
fig.suptitle('Test Result of Real-World Traces\nFLIN vs WEAR: Storage Trace Comparison\n(Azure Storage Traces)', 
             fontsize=18, fontweight='bold', y=0.98)

# Single region for now
regions = ['Storage Region 1\n(2019-10)']
x = np.arange(len(regions))
bar_width = 0.35

# Colors matching original PPT
flin_color = '#E07B54'  # Coral/salmon red
wear_color = '#5CB85C'  # Green

# --- Subplot 1: Wear Distribution (CV) ---
ax1 = axes[0, 0]
bars1_flin = ax1.bar(x - bar_width/2, [flin_data['cv']], bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars1_wear = ax1.bar(x + bar_width/2, [wear_data['cv']], bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax1.set_title('Wear Distribution (CV)\n↓ Lower = More Uniform', fontsize=13, fontweight='bold')
ax1.set_ylabel('Coefficient of Variation', fontsize=11)
ax1.set_xticks(x)
ax1.set_xticklabels(regions, fontsize=10)
ax1.legend(loc='upper right', fontsize=10)
ax1.set_ylim(0, 2.0)
ax1.grid(axis='y', alpha=0.3)
# Add value labels
for bar in bars1_flin:
    ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.03, f'{flin_data["cv"]:.3f}', ha='center', va='bottom', fontsize=11, fontweight='bold')
for bar in bars1_wear:
    ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.03, f'{wear_data["cv"]:.3f}', ha='center', va='bottom', fontsize=11, fontweight='bold')

# --- Subplot 2: Maximum Block Erase Count ---
ax2 = axes[0, 1]
bars2_flin = ax2.bar(x - bar_width/2, [flin_data['max_erase']], bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars2_wear = ax2.bar(x + bar_width/2, [wear_data['max_erase']], bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax2.set_title('Maximum Block Erase Count\n↓ Lower = Longer Lifetime', fontsize=13, fontweight='bold')
ax2.set_ylabel('Max Erase Count', fontsize=11)
ax2.set_xticks(x)
ax2.set_xticklabels(regions, fontsize=10)
ax2.legend(loc='upper right', fontsize=10)
ax2.set_ylim(0, 20)
ax2.grid(axis='y', alpha=0.3)
# Add value labels
for bar in bars2_flin:
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3, f'{int(flin_data["max_erase"])}', ha='center', va='bottom', fontsize=11, fontweight='bold')
for bar in bars2_wear:
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3, f'{int(wear_data["max_erase"])}', ha='center', va='bottom', fontsize=11, fontweight='bold')

# --- Subplot 3: Erase Count Spread ---
ax3 = axes[1, 0]
bars3_flin = ax3.bar(x - bar_width/2, [flin_data['spread']], bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars3_wear = ax3.bar(x + bar_width/2, [wear_data['spread']], bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax3.set_title('Erase Count Spread\n↓ Lower = More Balanced', fontsize=13, fontweight='bold')
ax3.set_ylabel('Erase Count Range (Max - Min)', fontsize=11)
ax3.set_xticks(x)
ax3.set_xticklabels(regions, fontsize=10)
ax3.legend(loc='upper right', fontsize=10)
ax3.set_ylim(0, 20)
ax3.grid(axis='y', alpha=0.3)
# Add value labels
for bar in bars3_flin:
    ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3, f'{int(flin_data["spread"])}', ha='center', va='bottom', fontsize=11, fontweight='bold')
for bar in bars3_wear:
    ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3, f'{int(wear_data["spread"])}', ha='center', va='bottom', fontsize=11, fontweight='bold')

# --- Subplot 4: Slowdown Fairness ---
ax4 = axes[1, 1]
bars4_flin = ax4.bar(x - bar_width/2, [flin_data['fairness']], bar_width, label='FLIN (Before)', color=flin_color, edgecolor='darkred', linewidth=1.5)
bars4_wear = ax4.bar(x + bar_width/2, [wear_data['fairness']], bar_width, label='WEAR (After)', color=wear_color, edgecolor='darkgreen', linewidth=1.5)
ax4.set_title('Slowdown Fairness\n↑ Higher = Fairer', fontsize=13, fontweight='bold')
ax4.set_ylabel('Slowdown Fairness (min/max)', fontsize=11)
ax4.set_xticks(x)
ax4.set_xticklabels(regions, fontsize=10)
ax4.legend(loc='upper right', fontsize=10)
ax4.set_ylim(0, 0.30)
ax4.grid(axis='y', alpha=0.3)
# Add value labels
for bar in bars4_flin:
    ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005, f'{flin_data["fairness"]:.4f}', ha='center', va='bottom', fontsize=11, fontweight='bold')
for bar in bars4_wear:
    ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005, f'{wear_data["fairness"]:.4f}', ha='center', va='bottom', fontsize=11, fontweight='bold')

plt.tight_layout(rect=[0, 0, 1, 0.95])
plt.savefig('thesis_chart_final.png', dpi=150, bbox_inches='tight', facecolor='white')
plt.close()

print("=" * 70)
print("Chart saved to thesis_chart_final.png")
print("=" * 70)
print("\nResults Summary (Storage Region 1 - 1.34M Requests):")
print("-" * 70)
print(f"{'Metric':<35} {'FLIN':>10} {'WEAR':>10} {'Improvement':>12}")
print("-" * 70)
print(f"{'Wear Distribution (CV)':<35} {flin_data['cv']:>10.3f} {wear_data['cv']:>10.3f} {(1-wear_data['cv']/flin_data['cv'])*100:>11.1f}%")
print(f"{'Maximum Block Erase Count':<35} {flin_data['max_erase']:>10} {wear_data['max_erase']:>10} {(1-wear_data['max_erase']/flin_data['max_erase'])*100:>11.1f}%")
print(f"{'Erase Count Spread':<35} {flin_data['spread']:>10} {wear_data['spread']:>10} {(1-wear_data['spread']/flin_data['spread'])*100:>11.1f}%")
print(f"{'Slowdown Fairness (↑ better)':<35} {flin_data['fairness']:>10.4f} {wear_data['fairness']:>10.4f} {(wear_data['fairness']/flin_data['fairness']-1)*100:>11.1f}%")
print("=" * 70)

