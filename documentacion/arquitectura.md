# Arquitectura y responsabilidades

La API se divide por responsabilidades para reducir acoplamiento:

1. **Rutas (`app/api`)**: contrato HTTP, códigos de estado y dependencias.
2. **Esquemas (`app/esquemas`)**: contratos Pydantic para entrada y salida.
3. **Servicios (`app/servicios`)**: reglas de negocio, orquestación y transacciones.
4. **Repositorios (`app/repositorios`)**: acceso y consultas a persistencia.
5. **Modelos (`app/modelos`)**: representación del esquema relacional.
6. **Núcleo (`app/nucleo`)**: configuración, seguridad transversal y permisos.

El primer caso de uso implementado es el registro del experto; ver [su contrato y controles](./registro_experto.md).

La formación común de expertos se administra desde el panel, con cursos en borrador/publicados y progreso individual de evaluaciones. La regla de elegibilidad empresarial exige aprobación del perfil y completar todos los cursos publicados; cualquier futura ruta de búsqueda debe reutilizarla.

Al añadir un caso de uso, mantener la ruta delgada. Los servicios no deben depender de FastAPI y los repositorios no deben decidir reglas de negocio. La inyección de dependencias de FastAPI proporciona sesiones y servicios a las rutas.

El motor de coincidencias debe aplicar primero los requisitos obligatorios y después calcular el ranking entre los perfiles elegibles. La explicación del ranking forma parte del resultado, y administración revisa los candidatos antes de presentarlos.

La primera implementación local del motor, sus filtros, contratos HTTP y límites están descritos en [motor_matching.md](./motor_matching.md). No se transmiten documentos ni datos personales a servicios de embeddings externos.
