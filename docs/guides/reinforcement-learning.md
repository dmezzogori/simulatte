# Reinforcement learning (experimental)

This page shows how to wrap a simulation as a [Gymnasium](https://gymnasium.farama.org/) environment, so that a
reinforcement-learning library can train an agent on it. After it you can write the environment for a decision
of your own model.

!!! warning "Experimental"
    `simulatte.experimental` is not stable: its names and behaviour can change in any release.

You need the `rl` extra, which installs Gymnasium, and the parts of a shop from
[Build a shop by hand](../tutorials/basic-manufacturing-system.md):

```bash
pip install "simulatte[rl]"
```

## Write the environment

Subclass `SimulatteEnv`, set the two spaces in `__init__`, and implement six methods. The base class provides
`reset`, `step` and `close` and calls your methods in order.

| Method | Required | What you write |
|---|---|---|
| `setup(*, seed, options)` | yes | build the simulation for a new episode |
| `apply_action(action)` | yes | apply the action and run the simulation to the next decision |
| `get_observation()` | yes | the observation, read from the simulation |
| `compute_reward(action)` | yes | the reward of the step |
| `is_terminated()` | yes | whether the episode reached its natural end |
| `is_truncated()` | yes | whether the episode is cut short, for example at a time limit |
| `teardown()` | no | release what `setup` built; called before each new `setup` and by `close` |
| `get_info()` | no | the info dictionary of a step; `reset` returns an empty one |

In `step`, the base class calls `apply_action`, `get_observation`, `compute_reward`, `is_terminated`,
`is_truncated` and `get_info`, in that order. Calling `step` before `reset`, or after an episode has ended,
raises `RuntimeError`.

## A complete program

The agent controls the release of a shop of three machines. Every half time unit it holds the pool or releases
its oldest job, and it is penalised for each job in the pool or on the floor. The program runs one episode under
two fixed policies; a learning library would call `reset` and `step` in the same way.

```python
import numpy as np
from gymnasium import spaces

from simulatte import Environment
from simulatte.experimental.gymnasium import SimulatteEnv
from simulatte.psp import PreShopPool
from simulatte.scenario import Scenario


class ReleaseEnv(SimulatteEnv):
    """Every half time unit the agent holds the pool (0) or releases its oldest job (1)."""

    def __init__(self):
        super().__init__()
        self.observation_space = spaces.Box(low=0.0, high=np.inf, shape=(2,), dtype=np.float64)
        self.action_space = spaces.Discrete(2)

    def setup(self, *, seed, options):
        if seed is None:
            seed = int(self.np_random.integers(2**31))
        self.sim = Environment(seed=seed)
        scenario = Scenario(n_servers=3)
        self.shop_floor, servers = scenario.build_floor(self.sim)
        self.psp = PreShopPool(env=self.sim, shopfloor=self.shop_floor)
        scenario.build_router(self.sim, self.shop_floor, servers, psp=self.psp)

    def teardown(self):
        self.sim.close()

    def apply_action(self, action):
        if action == 1 and not self.psp.empty:
            self.psp.release(next(iter(self.psp.jobs)))
        self.sim.run(until=self.sim.now + 0.5)

    def get_observation(self):
        return np.array([len(self.psp), len(self.shop_floor.jobs)], dtype=np.float64)

    def compute_reward(self, action):
        return -float(len(self.psp) + len(self.shop_floor.jobs))

    def is_terminated(self):
        return False

    def is_truncated(self):
        return self.sim.now >= 500

    def get_info(self):
        return {"jobs_done": len(self.shop_floor.jobs_done)}


env = ReleaseEnv()
env.action_space.seed(0)
for name, policy in {"random": lambda: env.action_space.sample(), "always release": lambda: 1}.items():
    observation, info = env.reset(seed=42)
    total, done = 0.0, False
    while not done:
        observation, reward, terminated, truncated, info = env.step(policy())
        total += reward
        done = terminated or truncated
    print(f"{name:<15} return {total:9.1f}   jobs completed {info['jobs_done']}")
env.close()
```

```text
random          return  -70891.0   jobs completed 529
always release  return  -17086.0   jobs completed 647
```

This block has no Run button: Gymnasium is not installed in the browser's Python.

## Seeds

Gymnasium seeds `self.np_random` when `reset(seed=...)` is called. Simulatte draws from the streams of its own
`Environment`, so pass a seed to it in `setup`, as the program does: the seed of the episode when there is one,
and otherwise a number drawn from `self.np_random`. An episode is then reproducible from the seed given to
`reset`.

Draw from `self.np_random` or from `self.sim.rng("a-name")` in your own methods, never from the `random` module.

## Where to go next

- The [API reference](../api/experimental.md) of `SimulatteEnv`.
- [Writing a release rule](../production/reference.md#writing-a-release-rule) lists what an action can do with
  the pool.
