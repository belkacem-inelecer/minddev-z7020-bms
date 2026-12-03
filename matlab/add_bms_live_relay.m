function add_bms_live_relay(holdBlock)
% Call with the existing Zero-Order Hold block selected, or pass its path.
if nargin == 0
    holdBlock = gcb;
end
assert(~isempty(holdBlock) && strcmp(get_param(holdBlock,"BlockType"),"ZeroOrderHold"), ...
    "Select the Zero-Order Hold block that feeds To Workspace.");
parent = get_param(holdBlock,"Parent");
assert(isempty(find_system(parent,"SearchDepth",1,"Name","BMS Live Relay")), ...
    "The relay block already exists in this system.");
assert(exist("BmsLiveRelay","class") == 8, "Add BmsLiveRelay.m to the MATLAB path.");
p = get_param(holdBlock,"Position");
left = p(3) + 80;
top = p(4) + 80;
sender = add_block("simulink/User-Defined Functions/MATLAB System", ...
    [parent '/BMS Live Relay'], "System", "BmsLiveRelay", ...
    "SimulateUsing", "Interpreted execution", ...
    "Position", [left top left+125 top+60]);
holdPorts = get_param(holdBlock,"PortHandles");
senderPorts = get_param(sender,"PortHandles");
add_line(parent,holdPorts.Outport(1),senderPorts.Inport(1),"autorouting","on");
names = ["Board fault mask","Board discharge enable"];
for index = 1:numel(names)
    y = top + (index-1)*56;
    sink = add_block("simulink/Sinks/Display", string(parent) + "/" + names(index), ...
        "Position",[left+190 y left+295 y+36], "MakeNameUnique","on");
    sinkPorts = get_param(sink,"PortHandles");
    add_line(parent,senderPorts.Outport(index),sinkPorts.Inport(1),"autorouting","on");
end
end
