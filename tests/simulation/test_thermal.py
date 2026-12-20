import pytest
from simulation.physics.thermal import calculate_heat_transfer, update_temperature


@pytest.mark.parametrize("generated,removed,dt,expected", [(800,300,10,310.5),(300,300,10,310),(0,300,10,309.7),(800,300,0,310),(0,-300,10,310.3)])
def test_temperature(generated, removed, dt, expected):
    assert update_temperature(310, generated, removed, 10000, dt) == pytest.approx(expected)


@pytest.mark.parametrize("process,ambient,expected", [(310,300,100),(290,300,-100),(300,300,0),(0,0,0)])
def test_transfer(process, ambient, expected):
    assert calculate_heat_transfer(10, process, ambient) == expected


def test_capacity_and_result():
    with pytest.raises(ValueError):
        update_temperature(310,800,300,0,10)
    with pytest.raises(ValueError):
        update_temperature(1,0,100,1,1)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1", True])
@pytest.mark.parametrize("index", range(3))
def test_calculate_heat_transfer_invalid(bad, index):
    args = [10,310,300]
    args[index] = bad
    with pytest.raises((ValueError, TypeError)):
        calculate_heat_transfer(*args)


@pytest.mark.parametrize("index", [0,1,2])
def test_calculate_heat_transfer_negative(index):
    args = [10,310,300]
    args[index] = -1
    with pytest.raises(ValueError):
        calculate_heat_transfer(*args)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1", True])
@pytest.mark.parametrize("index", range(5))
def test_update_temperature_invalid(bad, index):
    args = [310,800,300,10000,10]
    args[index] = bad
    with pytest.raises((ValueError, TypeError)):
        update_temperature(*args)


@pytest.mark.parametrize("index", [0,1,3,4])
def test_update_temperature_negative(index):
    args = [310,800,300,10000,10]
    args[index] = -1
    with pytest.raises(ValueError):
        update_temperature(*args)
