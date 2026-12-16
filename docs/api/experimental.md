# Experimental

This page lists the experimental modules. At present there is one, the Gymnasium wrapper.

`SimulatteEnv` wraps a simulation as a [Gymnasium](https://gymnasium.farama.org/) environment for reinforcement
learning. You subclass it and implement six methods; the base class handles `reset`, `step` and `close`.
[Reinforcement learning](../guides/reinforcement-learning.md) and the
[Gymnasium wrapper tutorial](../tutorials/gymnasium-wrapper.md) show how.

!!! warning "Experimental modules change without notice"
    A release may change or remove anything under `simulatte.experimental`.

## Gymnasium wrapper

::: simulatte.experimental.SimulatteEnv
