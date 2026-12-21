import pandas as pd
from sklearn.model_selection import train_test_split
from inspect_ai4i import RAW, FIELDS

SEED = 42
INPUTS = ['product_type', 'air_temperature', 'process_temperature',
          'rotational_speed', 'torque', 'tool_wear']
TARGET = 'Machine failure'


def partitions():
    frame = pd.read_csv(RAW / 'ai4i2020.csv')
    if list(frame) != FIELDS:
        raise ValueError('Run inspect_ai4i.py to verify the source')
    frame = frame.rename(columns=dict(zip(FIELDS[2:8], INPUTS)))
    dev, test = train_test_split(frame, test_size=1500, random_state=SEED,
                                 stratify=frame[TARGET])
    train, valid = train_test_split(dev, test_size=1500, random_state=SEED,
                                    stratify=dev[TARGET])
    return train, valid, test
