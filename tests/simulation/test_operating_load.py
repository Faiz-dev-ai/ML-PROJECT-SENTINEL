import pytest
from simulation.physics.operating_load import calculate_running_torque


@pytest.mark.parametrize("bad", [-1,float("nan"),float("inf"),-float("inf"),None,"1",True])
@pytest.mark.parametrize("index", range(3))
def test_invalid(index,bad):
    args = [15,50,0.5]
    args[index] = bad
    with pytest.raises((ValueError,TypeError)):
        calculate_running_torque(*args)


def test_load_above_one():
    with pytest.raises(ValueError):
        calculate_running_torque(15,50,1.01)
