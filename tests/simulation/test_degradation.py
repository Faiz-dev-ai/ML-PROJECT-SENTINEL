import pytest
from simulation.physics.degradation import accumulate_usage


@pytest.mark.parametrize("usage,rate,dt,expected", [(100,1.5,10,115),(100,1.5,0,100),(100,0,10,100),(0,0,0,0)])
def test_usage(usage,rate,dt,expected):
    assert accumulate_usage(usage,rate,dt) == expected


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1", True])
@pytest.mark.parametrize("index", range(3))
def test_accumulate_usage_invalid(bad, index):
    args = [100,1.5,10]
    args[index] = bad
    with pytest.raises((ValueError, TypeError)):
        accumulate_usage(*args)


@pytest.mark.parametrize("index", [0,1,2])
def test_accumulate_usage_negative(index):
    args = [100,1.5,10]
    args[index] = -1
    with pytest.raises(ValueError):
        accumulate_usage(*args)
