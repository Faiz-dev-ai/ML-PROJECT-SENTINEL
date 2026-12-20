import pytest
from simulation.physics.energy import calculate_heat_generation


@pytest.mark.parametrize("bad", [-1,float("nan"),float("inf"),-float("inf"),None,"1",True])
@pytest.mark.parametrize("index", range(2))
def test_invalid(index,bad):
    args = [100,0.1]
    args[index] = bad
    with pytest.raises((ValueError,TypeError)):
        calculate_heat_generation(*args)
