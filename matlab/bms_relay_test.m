function bms_relay_test(baseUrl, token, expectBoard)
if nargin < 3
    expectBoard = false;
end
% Post one simulated sample and wait for the Windows Python acknowledgment.
baseUrl = strip(string(baseUrl), "right", "/");
assert(startsWith(baseUrl, "https://"), "Use the relay's HTTPS URL.");
opts = weboptions("MediaType", "application/json", "Timeout", 5, ...
    "HeaderFields", ["Authorization", "Bearer " + string(token)]);
sample = struct("id", int32(randi(2^31-1)), "battery_mv", int32(4154), ...
    "current_ma", int32(415), "ntc_uv", int32(1650000));
webwrite(baseUrl + "/sample", jsonencode(sample), opts);
fprintf("Sent sample %d. Run the Windows acknowledgment command.\n", sample.id);
started = tic;
while toc(started) < 45
    response = webread(baseUrl + "/ack", opts);
    ack = response.ack;
    if isstruct(ack) && ack.id == sample.id && strcmp(ack.status, "received")
        if expectBoard
            assert(isfield(ack, "board_reply") && ...
                strcmp(ack.board_reply, "RESULT,0,0,1") && ...
                ack.fault_mask == 0 && ack.discharge_enable == 1, ...
                "Expected a healthy reply from the board.");
            fprintf("BMS BOARD RELAY PASS: sample %d returned %s.\n", sample.id, ack.board_reply);
            return
        end
        fprintf("PASS: Python acknowledged sample %d.\n", sample.id);
        return
    end
    pause(0.5)
end
error("Timed out waiting for Python to acknowledge sample %d.", sample.id);
end
