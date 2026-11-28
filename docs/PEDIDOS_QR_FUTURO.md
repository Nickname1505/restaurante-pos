# Pedidos por QR desde la mesa

**Estado:** idea de producto posterior al MVP.

Cada mesa tendría un QR que abre una web en el celular. El cliente confirma que aparece el número de su mesa, consulta el menú, arma su pedido y lo envía a la cuenta abierta de esa mesa. También puede pedir asistencia a un mesero desde la misma página.

## Experiencia del cliente

1. Escanea el QR en la mesa y ve su número y el nombre de la sucursal.
2. Consulta el menú con precios y disponibilidad. Puede elegir opciones del platillo y revisar el total en el carrito.
3. Usa «Enviar pedido» y recibe confirmación cuando el POS lo registra. Si falla la conexión, conserva el carrito y puede reintentar sin duplicar el pedido.
4. Usa «Llamar al mesero» desde la carta o el carrito. La web muestra que la solicitud está pendiente y, cuando el equipo la toma, indica que alguien va en camino.

En móvil, la mesa y el estado del pedido deben ser fáciles de encontrar. La carta puede compartir la identidad visual del restaurante y reservar su color principal para «Enviar pedido». Las fotografías de platillos aportan el color principal del contenido. Las etiquetas y el contraste deben permitir leer los estados aunque el usuario no distinga los colores.

## Personalización visual por restaurante

**Estado:** idea posterior al MVP. La paleta rosa mexicano y obsidiana del restaurante de prueba sirve como primera referencia.

- Sugerir paletas según el tipo de cocina o concepto del local. La sugerencia es un punto de partida que cada restaurante puede aceptar, cambiar o restablecer.
- Permitir que las personas autorizadas ajusten colores de marca, fondos, texto, acciones y acentos. Mostrar una vista previa del POS y de la carta por QR antes de guardar.
- Hacer que el logotipo vectorial tome por defecto el color principal de cada paleta. La paleta puede definir un color de logo propio con `--pos-logo-color` en cada modo.
- Preparar cada paleta en modo claro y oscuro. Proponer una variante oscura a partir de los colores elegidos y permitir ajustarla de forma independiente. Mantener legibles el texto, los controles y los estados en ambas variantes. Si una combinación pierde contraste, mostrar cuál falla y sugerir un ajuste.
- Definir si la marca se guarda por restaurante o por sucursal y cómo se comparte entre el POS y la carta. El selector de tema, el catálogo de paletas y el editor de colores quedan en esta fase futura.

## Experiencia del equipo

- El POS muestra la mesa, la hora y los artículos de cada pedido nuevo. El restaurante decidirá si el mesero lo confirma antes de enviarlo a cocina o si entra directamente a la cola de preparación.
- Las llamadas aparecen en una bandeja de servicio identificadas por mesa. Un mesero puede marcar una llamada como atendida. Mientras esté pendiente, pulsaciones adicionales conservan una sola solicitud.
- Cuando se cierra la cuenta, termina la sesión de servicio. El QR impreso sigue asociado a la mesa para la siguiente visita.

## Decisiones para cuando se priorice

- Determinar cómo habilitar y expirar una sesión por mesa. El QR identifica la mesa, mientras que el servicio valida que tenga una visita activa antes de aceptar pedidos o avisos.
- Elegir si la web estará disponible solo en la red del restaurante o desde Internet. El POS actual usa una API local. La interfaz para clientes necesitará sus propios permisos y una conexión segura acorde al modo elegido.
- Definir cuándo se validan disponibilidad, modificadores y precios, qué pasa con un pedido al cerrar o trasladar una mesa y cómo se atienden avisos en horas de alta demanda.
- Evaluar la experiencia con celulares del personal y clientes. Priorizar que la mesa se identifique correctamente, que un reintento produzca un solo pedido y que cada llamada llegue a la persona adecuada.

Antes de desarrollar esta idea, el MVP debe resolver el flujo que la sostiene: abrir una mesa, registrar una comanda y cobrar la cuenta desde el POS. Pagos en línea, reservas y cuentas de cliente se pueden evaluar por separado.
