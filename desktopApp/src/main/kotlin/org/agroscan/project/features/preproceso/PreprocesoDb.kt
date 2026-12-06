package org.agroscan.project.features.preproceso

import org.agroscan.project.core.Database
import java.sql.Connection
import java.util.UUID

/** Lo que el preprocesamiento necesita saber de la misión de un vuelo (los parámetros con que se planeó), según la base. */
object PreprocesoDb {

    /**
     * El traslape frontal (%) con que se planeó la misión de [vueloUuid]: los cuadros que se extraen del video deben respetarlo. null si el vuelo
     * aún no llegó a la base o ésta no responde (entonces el módulo usa su valor por defecto).
     */
    fun solapeFrontalPct(vueloUuid: String): Double? = runCatching {
        Database.connect().use { solapeFrontalPct(it, vueloUuid) }
    }.getOrNull()

    internal fun solapeFrontalPct(c: Connection, vueloUuid: String): Double? =
        c.prepareStatement(
            """
            SELECT p.traslape_frontal_pct
            FROM vuelo v JOIN mision m ON m.id = v.mision_id JOIN parametros_vuelo p ON p.id = m.parametros_id
            WHERE v.id = ?
            """
        ).use { st ->
            st.setObject(1, UUID.fromString(vueloUuid))
            st.executeQuery().use { rs -> if (rs.next()) rs.getDouble(1).takeUnless { rs.wasNull() } else null }
        }
}
