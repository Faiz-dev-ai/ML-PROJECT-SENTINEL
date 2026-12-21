from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns
from dataset import partitions, INPUTS, TARGET

OUT = Path(__file__).parent / 'docs'


def explore():
    train, _, _ = partitions()
    x = train[INPUTS[1:]]
    stats = x.describe().T
    iqr = stats['75%'] - stats['25%']
    stats['outside_iqr_fences'] = ((x < stats['25%'] - 1.5*iqr) |
                                   (x > stats['75%'] + 1.5*iqr)).sum()
    stats.to_csv(OUT/'statistics.csv', float_format='%.5f')
    flags = train[['TWF','HDF','PWF','OSF','RNF']]
    print(train.shape, train.isna().sum().sum(), train.duplicated().sum())
    print(train.groupby('product_type')[TARGET].agg(['size','sum','mean']))
    print(flags.sum(), 'target disagreements', (flags.any(axis=1) != train[TARGET]).sum())
    print(stats[['mean','50%','outside_iqr_fences']])
    sns.set_theme(style='whitegrid', font_scale=.85)
    fig, axes = plt.subplots(2, 3, figsize=(13, 7), layout='constrained')
    sns.histplot(x=x.torque, bins=35, ax=axes[0,0])
    axes[0,0].set(title='Where does torque concentrate?', xlabel='Torque (Nm)')
    sns.boxplot(data=train, x=TARGET, y='tool_wear', ax=axes[0,1])
    axes[0,1].set(title='Does wear differ by label?', ylabel='Wear (min)')
    sns.countplot(data=train, x=TARGET, ax=axes[0,2])
    axes[0,2].bar_label(axes[0,2].containers[0])
    axes[0,2].set_title('How rare are failures?')
    corr = x.corr().set_axis(['Air','Process','RPM','Torque','Wear'])
    corr.columns = corr.index
    sns.heatmap(corr, annot=True, fmt='.2f', cmap='vlag', center=0,
                ax=axes[1,0], cbar=False)
    axes[1,0].set_title('Which signals move together?')
    sns.scatterplot(data=train.sort_values(TARGET), x='rotational_speed', y='torque',
                    hue=TARGET, s=10, palette=['#387795','#e44822'], linewidth=0, ax=axes[1,1])
    axes[1,1].set(title='Where do failures cluster?', xlabel='RPM', ylabel='Torque (Nm)')
    flags.sum().plot.bar(ax=axes[1,2], rot=0, color='#227b70')
    axes[1,2].set(title='Which flags occur most?', ylabel='Flagged rows')
    fig.suptitle('AI4I  |  Training observations only', fontsize=16)
    fig.savefig(OUT/'eda.png', dpi=150)
    plt.close(fig)
    print(corr.loc['RPM','Torque'], train.groupby(TARGET).tool_wear.median())


if __name__ == '__main__':
    explore()
