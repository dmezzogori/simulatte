# Plant warehouse

This page is the index of the plant warehouse API. Use it to find the page that lists a name.

Every name is imported from `simulatte.intralogistics.plant`, which `import simulatte` does not load. To learn
the model, start from the [plant overview](../../plant/index.md).

## Pages

| Page | What it lists |
|------|---------------|
| [Configuration](configuration.md) | `PlantConfig` and its parts, `validate`, `Problem` and the functions that return the reference plants |
| [Sizing](sizing.md) | `size` and the records of `SizingReport` |
| [Geometry and network](geometry.md) | `plant_geometry`, `plant_network` and the records they return |
| [Building a plant](building.md) | `build_plant`, `preflight`, `Plant`, `PlantCoordinator`, lines, batches and orders |
| [Controller, slots and view](slots-and-view.md) | `PlantController`, the slot protocols, the decisions, `PlantView` and the triggers |
| [Reference policies](policies.md) | `REFERENCE_POLICIES`, `policy`, `plant_controller` and the named policies |
| [Demand](demand.md) | `Order`, the generator protocol, `DemandTrace`, the built-in generator and `prepare_demand` |
| [Profiles and calibration](profiles.md) | the order profiles, `construct_profiles` and `calibrate` |
| [KPIs and events](kpis-and-events.md) | `PlantKPIs`, `PlantCollectors` and the event classes |
