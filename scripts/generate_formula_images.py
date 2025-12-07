#!/usr/bin/env python3
"""Generate formula images for PPT."""

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# Use STIX fonts for better math rendering
plt.rcParams['mathtext.fontset'] = 'stix'
plt.rcParams['font.family'] = 'STIXGeneral'

def save_formula(formula, filename, title=None):
    """Save a formula as PNG image."""
    fig, ax = plt.subplots(figsize=(8, 2.5))
    ax.axis('off')
    
    if title:
        ax.text(0.5, 0.85, title, fontsize=14, ha='center', va='top', 
                fontweight='bold', color='#1a5276')
        ax.text(0.5, 0.35, formula, fontsize=28, ha='center', va='center')
    else:
        ax.text(0.5, 0.5, formula, fontsize=32, ha='center', va='center')
    
    plt.savefig(filename, dpi=200, bbox_inches='tight', facecolor='white', 
                edgecolor='none', pad_inches=0.2)
    plt.close()
    print(f'Saved: {filename}')

# Test simple formula first
print("Testing simple fraction...")
save_formula(r'$\frac{a}{b}$', 'docs/test_simple.png')

# Generate actual formulas
print("\nGenerating wear metric formulas...")

# Metric 1: Delta
save_formula(r'$\Delta = \max_i E_i - \min_i E_i$', 
             'docs/formula_m1_delta.png',
             'Metric 1 - Max-Min Erase Difference')

# Metric 2: Variance
save_formula(r'$Var(E) = \frac{1}{N} \sum_{i=1}^{N} (E_i - \mu)^2$', 
             'docs/formula_m2_variance.png',
             'Metric 2 - Variance of Erase Counts')

# Metric 3: Slowdown Fairness
save_formula(r'$F = \frac{\min_i S_i}{\max_i S_i}$', 
             'docs/formula_m3_slowdown.png',
             'Metric 3 - Slowdown Fairness')

# Metric 4: Lifetime
save_formula(r'$L = \frac{P_{max} - \max_i E_i}{R_{erase}}$', 
             'docs/formula_m4_lifetime.png',
             'Metric 4 - Estimated Remaining Lifetime')

# Metric 5: CV
save_formula(r'$CV = \frac{\sigma(E)}{\mu(E)}$', 
             'docs/formula_m5_cv.png',
             'Metric 5 - Coefficient of Variation')

print("\nAll formulas generated!")
print("\nFiles created in docs/ folder:")
print("  - formula_m1_delta.png")
print("  - formula_m2_variance.png")
print("  - formula_m3_slowdown.png")
print("  - formula_m4_lifetime.png")
print("  - formula_m5_cv.png")







