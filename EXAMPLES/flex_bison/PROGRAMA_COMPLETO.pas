program DemoRubrica;

{ Calcula el puntaje de un torneo de tres jugadores. }
const
  JUGADORES = 3;
var
  rondas, ronda, jugador, total, bono, descuentos: integer;

function Puntos(r, j: integer): integer;
begin
  Puntos := (r + j) * 2;
end;

procedure MostrarModalidad(cantidad: integer);
begin
  case cantidad of
    1: writeln('Modalidad corta');
    2: writeln('Modalidad normal');
    3: writeln('Modalidad larga');
  end;
end;

begin
  writeln('Escribe el numero de rondas (1 a 3).');
  readln(rondas);

  if rondas < 1 then
    rondas := 1;
  if rondas > 3 then
    rondas := 3;

  (* Suma los puntos de cada jugador en cada ronda. *)
  total := 0;
  for ronda := 1 to rondas do
    for jugador := 1 to JUGADORES do
      total := total + Puntos(ronda, jugador);

  writeln('Puntaje base: ', total);

  // Agrega tres puntos de bono.
  bono := 0;
  while bono < 3 do
  begin
    total := total + 1;
    bono := bono + 1;
  end;

  descuentos := 0;
  repeat
    total := total - 1;
    descuentos := descuentos + 1;
  until descuentos = 2;

  if total >= 40 then
    writeln('Meta alcanzada')
  else
    writeln('Meta pendiente');

  MostrarModalidad(rondas);
  writeln('Puntaje final: ', total);
end.
