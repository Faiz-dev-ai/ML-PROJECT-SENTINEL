import pytest
from simulation.physics.mechanics import rpm_to_angular_velocity, calculate_torque, calculate_mechanical_power


@pytest.mark.parametrize("rpm, expected", [(1500, 157.07963), (0, 0)])
def test_velocity(rpm, expected):
    assert rpm_to_angular_velocity(rpm) == pytest.approx(expected, abs=1e-5)


def test_torque():
    assert calculate_torque(100, 0.4) == 40
    assert calculate_torque(0, 0.4) == 0


@pytest.mark.parametrize("torque,rpm,expected", [(40,1500,6283.1853),(70,1000,7330.3829),(30,1200,3769.9112),(40,0,0),(0,1500,0)])
def test_power(torque, rpm, expected):
    assert calculate_mechanical_power(torque, rpm) == pytest.approx(expected, abs=1e-4)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1", True])
@pytest.mark.parametrize("index", range(1))
def test_rpm_to_angular_velocity_invalid(bad, index):
    args = [1500]
    args[index] = bad
    with pytest.raises((ValueError, TypeError)):
        rpm_to_angular_velocity(*args)


@pytest.mark.parametrize("index", [0])
def test_rpm_to_angular_velocity_negative(index):
    args = [1500]
    args[index] = -1
    with pytest.raises(ValueError):
        rpm_to_angular_velocity(*args)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1", True])
@pytest.mark.parametrize("index", range(2))
def test_calculate_torque_invalid(bad, index):
    args = [100,0.4]
    args[index] = bad
    with pytest.raises((ValueError, TypeError)):
        calculate_torque(*args)


@pytest.mark.parametrize("index", [0,1])
def test_calculate_torque_negative(index):
    args = [100,0.4]
    args[index] = -1
    with pytest.raises(ValueError):
        calculate_torque(*args)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1", True])
@pytest.mark.parametrize("index", range(2))
def test_calculate_mechanical_power_invalid(bad, index):
    args = [40,1500]
    args[index] = bad
    with pytest.raises((ValueError, TypeError)):
        calculate_mechanical_power(*args)


@pytest.mark.parametrize("index", [0,1])
def test_calculate_mechanical_power_negative(index):
    args = [40,1500]
    args[index] = -1
    with pytest.raises(ValueError):
        calculate_mechanical_power(*args)
