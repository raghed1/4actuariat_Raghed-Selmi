package tn.esprit.backend.service;

import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

@Component
class LegacyProjectsDataGuard implements ApplicationRunner {
    private final JdbcTemplate database;

    LegacyProjectsDataGuard(JdbcTemplate database) {
        this.database = database;
    }

    @Override
    public void run(ApplicationArguments args) {
        for (String table : new String[]{"projets", "projets_detailles"}) {
            Integer exists = database.queryForObject("""
                    select count(*) from information_schema.tables
                    where table_schema = database() and table_name = ?
                    """, Integer.class, table);
            if (exists != null && exists > 0 && Boolean.TRUE.equals(database.queryForObject(
                    "select exists(select 1 from " + table + ")", Boolean.class))) {
                throw new IllegalStateException(
                        "Legacy project data detected. Migrate into fresh volumes using docs/microservices.md.");
            }
        }
    }
}
