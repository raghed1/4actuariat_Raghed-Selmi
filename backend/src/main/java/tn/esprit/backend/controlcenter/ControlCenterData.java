package tn.esprit.backend.controlcenter;

import java.time.Instant;
import java.util.List;

record ControlCenterData(String id, String name, String source, String health, String message,
                         Instant observedAt, List<Table> tables, List<Metric> metrics) {
    record Table(String title, List<String> columns, List<List<String>> rows) {}
    record Metric(String id, String label, String unit, Double value, List<Point> history) {}
    record Point(double time, double value) {}

    static ControlCenterData unavailable(String id, String name, String source, String message) {
        return new ControlCenterData(id, name, source, "unknown", message, null, List.of(), List.of());
    }

    static ControlCenterData live(String id, String name, String health, String message, Table... tables) {
        return new ControlCenterData(id, name, "live", health, message, Instant.now(), List.of(tables), List.of());
    }
}
