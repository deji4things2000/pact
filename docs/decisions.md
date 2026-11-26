# Decisions

- Fixed-step RK4 bicycle integration is used initially.
- The forward-only scope clamps speed to zero or positive values.
- Shapely is optional; collision checks use rectangles and sweeps implemented in NumPy/Python.
- Pytest is capped below 9 because the available pytest-asyncio plugin is not compatible with pytest 9.
- Synthetic truth is only used by simulator/export code and must not be passed to detector inputs.
