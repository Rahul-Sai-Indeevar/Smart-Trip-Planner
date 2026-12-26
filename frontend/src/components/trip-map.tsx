"use client";

import * as L from "leaflet";
import { MarkerClusterGroup } from "leaflet.markercluster";
import { useEffect, useMemo } from "react";
import { MapContainer, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";

import { MODE_META } from "@/lib/constants";
import type { Leg, LocationSummary, MapBounds } from "@/lib/types";
import { escapeHtml, formatDuration, formatINR } from "@/lib/utils";

interface TripMapProps {
  locations: LocationSummary[];
  selectedPlace?: string | null;
  onSelectPlace?: (location: LocationSummary) => void;
  onViewportChange?: (bounds: MapBounds, zoom: number) => void;
  legs?: Leg[];
}

const INDIA_CENTER: [number, number] = [21.8, 79.4];

function ViewportReporter({
  onViewportChange,
}: {
  onViewportChange?: (bounds: MapBounds, zoom: number) => void;
}) {
  const map = useMap();

  useEffect(() => {
    if (!onViewportChange) return;
    const report = () => {
      const bounds = map.getBounds();
      onViewportChange(
        {
          min_lat: bounds.getSouth(),
          max_lat: bounds.getNorth(),
          min_lon: bounds.getWest(),
          max_lon: bounds.getEast(),
        },
        map.getZoom(),
      );
    };
    report();
    map.on("moveend", report);
    return () => {
      map.off("moveend", report);
    };
  }, [map, onViewportChange]);

  return null;
}

function MapController({
  locations,
  selectedPlace,
  legs,
}: {
  locations: LocationSummary[];
  selectedPlace?: string | null;
  legs?: Leg[];
}) {
  const map = useMap();

  useEffect(() => {
    if (!selectedPlace) return;
    const place = locations.find((location) => location.name === selectedPlace);
    if (!place || place.lat === null || place.lon === null) return;
    map.flyTo([place.lat, place.lon], Math.max(map.getZoom(), 6), {
      duration: 0.7,
    });
  }, [selectedPlace, locations, map]);

  useEffect(() => {
    if (!legs || legs.length === 0) return;
    const points: [number, number][] = [];
    for (const leg of legs) {
      if (leg.from_lat !== null && leg.from_lon !== null) {
        points.push([leg.from_lat, leg.from_lon]);
      }
      if (leg.to_lat !== null && leg.to_lon !== null) {
        points.push([leg.to_lat, leg.to_lon]);
      }
    }
    if (points.length === 0) return;
    map.fitBounds(L.latLngBounds(points), {
      padding: [54, 54],
      maxZoom: 6,
      animate: true,
    });
  }, [legs, map]);

  return null;
}

function LocationMarkers({
  locations,
  selectedPlace,
  onSelectPlace,
}: {
  locations: LocationSummary[];
  selectedPlace?: string | null;
  onSelectPlace?: (location: LocationSummary) => void;
}) {
  const map = useMap();

  useEffect(() => {
    const cluster = new MarkerClusterGroup({
      showCoverageOnHover: false,
      maxClusterRadius: 48,
      spiderfyOnMaxZoom: true,
      disableClusteringAtZoom: 8,
      iconCreateFunction: (markerCluster) => {
        const count = markerCluster.getChildCount();
        return L.divIcon({
          className: "stp-cluster-wrapper",
          html: `<div class="stp-cluster${count < 5 ? " stp-cluster-small" : ""}">${count}</div>`,
          iconSize: L.point(42, 42),
          iconAnchor: L.point(21, 21),
        });
      },
    });

    const markers: L.Marker[] = [];
    for (const location of locations) {
      if (location.lat === null || location.lon === null) continue;
      const selected = selectedPlace === location.name;
      const marker = L.marker([location.lat, location.lon], {
        icon: L.divIcon({
          className: "",
          html: `<div class="stp-marker${selected ? " stp-marker-selected" : ""}" aria-hidden="true">${escapeHtml(
            location.name.slice(0, 2).toUpperCase(),
          )}</div>`,
          iconSize: [34, 34],
          iconAnchor: [17, 17],
        }),
        title: location.name,
        alt: `${location.name}, ${location.state ?? "India"}`,
        keyboard: true,
      });
      marker.on("click", () => onSelectPlace?.(location));
      markers.push(marker);
    }
    cluster.addLayers(markers);
    map.addLayer(cluster as unknown as L.Layer);
    return () => {
      map.removeLayer(cluster as unknown as L.Layer);
    };
  }, [locations, selectedPlace, onSelectPlace, map]);

  return null;
}

export function TripMap({
  locations,
  selectedPlace,
  onSelectPlace,
  onViewportChange,
  legs = [],
}: TripMapProps) {
  const validLegs = useMemo(
    () =>
      legs.filter(
        (leg) =>
          leg.from_lat !== null &&
          leg.from_lon !== null &&
          leg.to_lat !== null &&
          leg.to_lon !== null,
      ),
    [legs],
  );

  return (
    <MapContainer
      center={INDIA_CENTER}
      zoom={4}
      minZoom={3}
      maxZoom={14}
      scrollWheelZoom
      className="h-full w-full"
      zoomControl
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <LocationMarkers
        locations={locations}
        selectedPlace={selectedPlace}
        onSelectPlace={onSelectPlace}
      />
      {validLegs.map((leg, index) => {
        const meta = MODE_META[leg.mode];
        const positions: [number, number][] = [
          [leg.from_lat as number, leg.from_lon as number],
          [leg.to_lat as number, leg.to_lon as number],
        ];
        return (
          <Polyline
            key={`${leg.from}-${leg.to}-${leg.mode}-${index}`}
            positions={positions}
            className="stp-route-leg"
            pathOptions={{
              color: meta.color,
              weight: 5,
              opacity: 0.9,
              dashArray: meta.dashArray,
              lineCap: "round",
              lineJoin: "round",
            }}
          >
            <Tooltip
              className="stp-route-tooltip"
              direction="top"
              offset={[0, -6]}
              sticky
            >
              {meta.label} · {leg.from} → {leg.to} ·{" "}
              {formatDuration(leg.time_mins)} · {formatINR(leg.cost)}
            </Tooltip>
          </Polyline>
        );
      })}
      <MapController
        locations={locations}
        selectedPlace={selectedPlace}
        legs={validLegs}
      />
      <ViewportReporter onViewportChange={onViewportChange} />
    </MapContainer>
  );
}
