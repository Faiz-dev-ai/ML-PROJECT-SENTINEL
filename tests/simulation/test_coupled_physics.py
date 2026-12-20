import math
from dataclasses import replace, FrozenInstanceError
import pytest
from simulation.models.configuration import MachineConfiguration
from simulation.models.state import MachineState, OperatingInputs, Environment
from simulation.models.coupled_physics import calculate_step
from simulation.physics.operating_load import calculate_running_torque
from simulation.physics.rotational_dynamics import update_rotational_speed
from simulation.physics.energy import calculate_heat_generation

C = MachineConfiguration(15, 50, 1500, 2, .1, 10000, 25)
S = MachineState(1500, 310, 100)
E = Environment(298)


def step(load=.9, dt=10, state=S, config=C, cutting=True, target=1500):
    return calculate_step(state, config, OperatingInputs(target, load, cutting), E, dt)


@pytest.mark.parametrize("load,torque", [(.5,40),(.9,60),(.6,45)])
def test_load(load, torque):
    assert calculate_running_torque(15,50,load) == torque


def test_reference_and_reduction():
    high, low = step(), step(.6)
    assert high.torque == 60
    assert high.mechanical_power == pytest.approx(9424.77796077)
    assert high.heat_generated == pytest.approx(942.477796077)
    assert high.heat_removed == 300
    assert high.state.process_temperature == pytest.approx(310.642477796)
    assert high.state.tool_usage_minutes == pytest.approx(100+10/60)
    assert low.torque == 45
    assert low.mechanical_power == pytest.approx(7068.58347058)
    assert low.heat_generated < high.heat_generated
    assert 310 < low.state.process_temperature < high.state.process_temperature
    assert step() == high
    assert S == MachineState(1500,310,100)


def test_speed():
    assert update_rotational_speed(0,1500,2,2) == pytest.approx(1500*(1-math.exp(-1)))
    assert update_rotational_speed(1000,0,2,2) == pytest.approx(1000/math.e)
    assert update_rotational_speed(10,100,0,2) == 10
    with pytest.raises(ValueError):
        update_rotational_speed(0,100,1,0)


def test_zero_and_stopped():
    assert step(dt=0).state == S
    stopped = step(state=MachineState(0,310,100), target=0)
    assert stopped.torque == stopped.mechanical_power == stopped.heat_generated == 0
    assert stopped.state.tool_usage_minutes == 100
    assert stopped.state.process_temperature < 310
    assert step(cutting=False).state.tool_usage_minutes == 100
    assert step(load=0).state.tool_usage_minutes == 100
    assert step(cutting=False).torque == 15


def test_equilibrium_and_stability():
    equilibrium = 298 + step().heat_generated/25
    assert step(state=replace(S,process_temperature=equilibrium)).state.process_temperature == pytest.approx(equilibrium)
    step(dt=400)
    with pytest.raises(ValueError):
        step(dt=401)
    assert step(config=replace(C,cooling_conductance=0)).heat_removed == 0


def test_energy_and_immutability():
    assert calculate_heat_generation(1000,.1) == 100
    assert calculate_heat_generation(1000,0) == 0
    assert calculate_heat_generation(1000,1) == 1000
    with pytest.raises(FrozenInstanceError):
        C.heat_fraction = .2
    for name in ("nominal_rpm","speed_time_constant","thermal_capacity"):
        with pytest.raises(ValueError):
            replace(C, **{name:0})


@pytest.mark.parametrize("bad", [-1, float("nan"),float("inf"),-float("inf"),None,"1",True])
@pytest.mark.parametrize("name", list(C.__dataclass_fields__))
def test_configuration_invalid(name,bad):
    with pytest.raises((ValueError,TypeError)):
        replace(C, **{name:bad})


@pytest.mark.parametrize("bad", [-1, float("nan"),float("inf"),None,"1",True])
@pytest.mark.parametrize("name", list(S.__dataclass_fields__))
def test_state_invalid(name,bad):
    with pytest.raises((ValueError,TypeError)):
        replace(S, **{name:bad})


@pytest.mark.parametrize("factory", [
    lambda: OperatingInputs(100,1.1,True), lambda: OperatingInputs(-1,0,True),
    lambda: OperatingInputs(0,0,1), lambda: Environment(-1),
    lambda: Environment(float("nan")), lambda: replace(C,heat_fraction=1.1),
    lambda: calculate_heat_generation(1,1.1), lambda: step(dt=-1),
    lambda: step(dt=float("inf")), lambda: calculate_step(None,C,OperatingInputs(0,0,False),E,1),
])
def test_invalid_inputs(factory):
    with pytest.raises((ValueError,TypeError)):
        factory()
