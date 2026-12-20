import pytest
from simulation.physics.rotational_dynamics import update_rotational_speed


@pytest.mark.parametrize("bad", [-1,float("nan"),float("inf"),-float("inf"),None,"1",True])
@pytest.mark.parametrize("index", range(4))
def test_invalid(index,bad):
    args = [0,1500,10,2]
    args[index] = bad
    with pytest.raises((ValueError,TypeError)):
        update_rotational_speed(*args)
