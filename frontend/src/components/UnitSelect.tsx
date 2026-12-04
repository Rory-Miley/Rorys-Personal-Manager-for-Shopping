import type { UnitSystem, UnitsMetadata } from "../types";

interface Props {
  value: string;
  onChange: (value: string) => void;
  unitsMeta: UnitsMetadata | null;
  unitSystem: UnitSystem;
  allowPackaging?: boolean;
  emptyLabel?: string;
  className?: string;
  ariaLabel?: string;
}

const FALLBACK_META: UnitsMetadata = {
  mass_metric: ["g", "kg"],
  mass_freedoms: ["oz", "lb"],
  volume_metric: ["ml", "L"],
  volume_freedoms: ["tsp", "tbsp", "fl oz", "cup", "pt", "qt", "gal"],
  packaging: ["jar", "tin", "pack", "bottle", "bag", "box", "bunch", "loaf", "clove"],
  convertible_units: [],
  mass_to_grams: {},
  volume_to_ml: {},
};

export function UnitSelect({
  value,
  onChange,
  unitsMeta,
  unitSystem,
  allowPackaging = true,
  emptyLabel = "No unit",
  className = "",
  ariaLabel = "Unit",
}: Props) {
  const meta = unitsMeta ?? FALLBACK_META;
  const weightUnits =
    unitSystem === "freedoms"
      ? [...meta.mass_freedoms, ...meta.mass_metric]
      : [...meta.mass_metric, ...meta.mass_freedoms];
  const volumeUnits =
    unitSystem === "freedoms"
      ? [...meta.volume_freedoms, ...meta.volume_metric]
      : [...meta.volume_metric, ...meta.volume_freedoms];

  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      aria-label={ariaLabel}
      className={className}
    >
      <option value="">{emptyLabel}</option>
      <optgroup label="Weight">
        {weightUnits.map((u) => (
          <option key={u} value={u}>
            {u}
          </option>
        ))}
      </optgroup>
      <optgroup label="Volume">
        {volumeUnits.map((u) => (
          <option key={u} value={u}>
            {u}
          </option>
        ))}
      </optgroup>
      {allowPackaging && (
        <optgroup label="Packaging">
          {meta.packaging.map((u) => (
            <option key={u} value={u}>
              {u}
            </option>
          ))}
        </optgroup>
      )}
    </select>
  );
}
