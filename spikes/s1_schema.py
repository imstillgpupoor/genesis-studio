"""S1: can every gs.options class produce a JSON schema for a generated inspector?"""

import inspect
import json
import sys

import genesis as gs
from genesis.options.options import Options


def all_option_classes():
    seen = {}
    stack = [Options]
    while stack:
        cls = stack.pop()
        for sub in cls.__subclasses__():
            if sub.__module__.startswith("genesis") and sub not in seen.values():
                seen[f"{sub.__module__}.{sub.__qualname__}"] = sub
                stack.append(sub)
    return dict(sorted(seen.items()))


def main():
    classes = all_option_classes()
    ok, failed, no_doc_fields, total_fields = [], [], 0, 0
    for name, cls in classes.items():
        if inspect.isabstract(cls):
            continue
        try:
            schema = cls.model_json_schema()
            ok.append(name)
            for fname, finfo in cls.model_fields.items():
                total_fields += 1
                if not finfo.description:
                    no_doc_fields += 1
        except Exception as e:  # noqa: BLE001
            failed.append((name, f"{type(e).__name__}: {str(e).splitlines()[0][:140]}"))

    print(f"option classes: {len(classes)}  schema ok: {len(ok)}  failed: {len(failed)}")
    print(f"fields: {total_fields}  fields without pydantic description: {no_doc_fields}")
    for name, err in failed:
        print(f"  FAIL {name}: {err}")

    # Show a representative schema
    for cls in (gs.morphs.URDF, gs.materials.Rigid, gs.options.RigidOptions):
        s = cls.model_json_schema()
        props = s.get("properties", {})
        print(f"\n== {cls.__module__}.{cls.__qualname__}: {len(props)} props")
        for k in list(props)[:8]:
            print(f"  {k}: {json.dumps(props[k])[:150]}")

    # Round-trip: dump and re-validate
    m = gs.morphs.URDF(file="urdf/panda_bullet/panda.urdf", pos=(0, 0, 0.1))
    dumped = m.model_dump(mode="json")
    m2 = gs.morphs.URDF(**{k: v for k, v in dumped.items()})
    print("\nround-trip URDF morph equal:", m2.model_dump(mode="json") == dumped)
    print("field-level frozen?", {k: f.frozen for k, f in gs.morphs.URDF.model_fields.items() if f.frozen})


if __name__ == "__main__":
    gs.init(backend=gs.cpu, logging_level="warning")
    sys.exit(main())
